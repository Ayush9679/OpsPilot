import asyncio
import json
from ...security.guardrails import (
    check_payload,
    GuardrailError,
    MAX_TOOL_BYTES
)
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import InMemorySaver

from ..sql_agent.graph import get_llm

from ...mcp_tools.client import (
    discover_tools,
    execute_validated_tool
)

from ...mcp_tools.validator import (
    build_tool_registry,
    validate_tool_call,
    ToolValidationError
)

from .state import ToolAgentState
from .prompts import TOOL_SELECTION_PROMPT


TOOL_TIMEOUT = 60

SUPPORTED_POLICIES = {
    "read_only",
    "computation",
    "draft_only",
    "local_write"
}


class ToolDecision(BaseModel):

    action: Literal["call_tool", "unsupported"]

    tool_name: str

    arguments_json: str

    reason: str


def build_tool_agent(
    llm=None,
    checkpointer=None,
    synchronous=False,
    approval_guard=None
):

    llm = llm if llm is not None else get_llm()

    selector = llm.with_structured_output(
        ToolDecision,
        method="function_calling"
    )

    # ==========================================
    # NODE 1: Discover authorized MCP tools
    # ==========================================

    async def discover(state: ToolAgentState):

        try:

            tools = await asyncio.wait_for(
                discover_tools(),
                timeout=TOOL_TIMEOUT
            )

            registry = build_tool_registry(tools)

            authorized = {
                name: tool
                for name, tool in registry.items()
                if tool["policy"] in SUPPORTED_POLICIES
            }

            if not authorized:

                return {
                    "status": "failed",
                    "error": "No authorized tools available"
                }

            return {
                "registry": authorized,
                "approved": False,
                "status": "tools_discovered"
            }

        except Exception:

            return {
                "status": "failed",
                "error": "MCP discovery failed"
            }

    # ==========================================
    # NODE 2: Intelligent tool selection
    # ==========================================

    async def select_tool(state: ToolAgentState):

        context = {
            "question": state["question"],
            "available_tools": state["registry"]
        }

        try:
            check_payload(context)

            decision = await selector.ainvoke([

                ("system", TOOL_SELECTION_PROMPT),

                (
                    "human",
                    json.dumps(context, default=str)
                )

            ])
            check_payload(decision.model_dump())

            if decision.action == "unsupported":

                return {
                    "status": "unsupported",
                    "error": decision.reason
                }

            arguments = json.loads(
                decision.arguments_json
            )

            return {
                "tool_name": decision.tool_name,
                "arguments": arguments,
                "status": "tool_selected"
            }

        except Exception:

            return {
                "status": "failed",
                "error": "Tool selection failed"
            }

    # ==========================================
    # NODE 3: Validate arguments and permissions
    # ==========================================

    def validate(state: ToolAgentState):

        try:
            check_payload(
                state["arguments"],
                max_bytes=MAX_TOOL_BYTES
            )

            validated = validate_tool_call(
                state["tool_name"],
                state["arguments"],
                state["registry"]
            )

            policy = validated["policy"]

            if policy not in SUPPORTED_POLICIES:

                raise ToolValidationError(
                    "Unsupported execution policy"
                )

            return {

                "arguments": validated["arguments"],

                "policy": policy,

                "approved": False,

                "status": (
                    "awaiting_approval"
                    if policy == "local_write"
                    else "validated"
                )
            }

        except (ToolValidationError, GuardrailError) as error:

            return {
                "status": "blocked",
                "error": str(error)
            }

    # ==========================================
    # NODE 4: Human approval
    # ==========================================

    def request_approval(state: ToolAgentState):

        decision = interrupt({

            "type": "tool_approval",

            "tool_name": state["tool_name"],

            "arguments": state["arguments"],

            "policy": state["policy"],

            "message": (
                "Approve this exact tool invocation?"
            )
        })

        # Only an explicit boolean True is accepted.

        if decision is not True:

            return {
                "approved": False,
                "status": "rejected",
                "answer": "Tool execution rejected."
            }

        return {
            "approved": True,
            "status": "approved"
        }

    # ==========================================
    # NODE 5: Controlled tool execution
    # ==========================================

    async def execute(state: ToolAgentState):
        check_payload(
        state["arguments"],
        max_bytes=MAX_TOOL_BYTES
        )

        try:

            if state["policy"] == "local_write":

                if state.get("approved") is not True:

                    raise ToolValidationError(
                        "Human approval required"
                    )

                if (
                    synchronous
                    or checkpointer is not None
                    or approval_guard is not None
                ):

                    if approval_guard is None:

                        raise ToolValidationError(
                            "Durable execution authorization required"
                        )

                    try:
                        approval_guard(state)
                    except Exception as error:
                        raise ToolValidationError(
                            "Durable execution authorization denied"
                        ) from error

            result = await asyncio.wait_for(

                execute_validated_tool(

                    tool_name=state["tool_name"],

                    arguments=state["arguments"],

                    expected_schema=state["registry"][
                        state["tool_name"]
                    ]["input_schema"],

                    expected_policy=state["policy"],

                    approved=state.get(
                        "approved", False
                    )
                ),

                timeout=TOOL_TIMEOUT
            )

            try:

                check_payload(
                result,
                max_bytes=MAX_TOOL_BYTES
                )

            except GuardrailError:

                return {
                    "status": "execution_unconfirmed",
                    "result": None,
                    "error": (
                    "Tool response failed security screening. "
                    "Do not automatically retry."
                    )
             }

            if not result["success"]:

                return {
                    "result": result,
                    "status": "failed",
                    "error": result["error"]
                }

            return {
                "result": result,
                "status": "executed"
            }

        except (ToolValidationError, GuardrailError) as error:

            return {
                "status": "blocked",
                "error": str(error)
            }

        except Exception:

            return {
                "status": "execution_unconfirmed",
                "error": (
                    "Tool execution could not be confirmed. "
                    "Do not automatically retry."
                )
            }

    # ==========================================
    # NODE 6: Grounded response
    # ==========================================

    def finalize(state: ToolAgentState):

        if state["status"] == "executed":

            return {
                "status": "success",
                "answer": json.dumps(
                    state["result"],
                    indent=2,
                    default=str,
                    ensure_ascii=True
                )
            }

        if state["status"] == "rejected":

            return {
                "answer": "Tool execution rejected."
            }

        return {
            "answer": state.get(
                "error",
                "Unable to complete the request"
            )
        }

    # ==========================================
    # Construct LangGraph workflow
    # ==========================================

    workflow = StateGraph(ToolAgentState)

    workflow.add_node(
        "discover_tools",
        (lambda state: asyncio.run(discover(state)))
        if synchronous else discover
    )

    workflow.add_node(
        "select_tool",
        (lambda state: asyncio.run(select_tool(state)))
        if synchronous else select_tool
    )

    workflow.add_node("validate_tool", validate)

    workflow.add_node("request_approval", request_approval)

    workflow.add_node(
        "execute_tool",
        (lambda state: asyncio.run(execute(state)))
        if synchronous else execute
    )

    workflow.add_node("finalize", finalize)

    workflow.add_edge(START, "discover_tools")

    workflow.add_conditional_edges(
        "discover_tools",
        lambda state: (
            "select_tool"
            if state["status"] == "tools_discovered"
            else "finalize"
        ),
        {
            "select_tool": "select_tool",
            "finalize": "finalize"
        }
    )

    workflow.add_conditional_edges(
        "select_tool",
        lambda state: (
            "validate_tool"
            if state["status"] == "tool_selected"
            else "finalize"
        ),
        {
            "validate_tool": "validate_tool",
            "finalize": "finalize"
        }
    )

    workflow.add_conditional_edges(
        "validate_tool",
        lambda state: (
            "request_approval"
            if state["status"] == "awaiting_approval"
            else "execute_tool"
            if state["status"] == "validated"
            else "finalize"
        ),
        {
            "request_approval": "request_approval",
            "execute_tool": "execute_tool",
            "finalize": "finalize"
        }
    )

    workflow.add_conditional_edges(
        "request_approval",
        lambda state: (
            "execute_tool"
            if state.get("approved") is True
            else "finalize"
        ),
        {
            "execute_tool": "execute_tool",
            "finalize": "finalize"
        }
    )

    workflow.add_edge("execute_tool", "finalize")

    workflow.add_edge("finalize", END)

    return workflow.compile(
        checkpointer=(
            checkpointer
            if checkpointer is not None
            else InMemorySaver()
        )
    )


# ==========================================
# Command-line interface
# ==========================================

async def main():

    question = input(
        "\nAsk OpsPilot: "
    ).strip()

    if not question or len(question) > 4000:

        raise ValueError("Invalid user request")

    agent = build_tool_agent()

    config = {

        "configurable": {
            "thread_id": uuid4().hex
        },

        "run_name": "OpsPilot-Tool-Agent",

        "tags": [
            "opspilot",
            "mcp",
            "tool-agent",
            "phase-5"
        ],

        "recursion_limit": 20
    }

    result = await agent.ainvoke(
        {
            "question": question,
            "status": "started",
            "approved": False
        },
        config=config
    )

    pending = result.get("__interrupt__")

    if pending:

        print("\nHUMAN APPROVAL REQUIRED:")

        print(json.dumps(
            pending[0].value,
            indent=2,
            default=str,
            ensure_ascii=True
        ))

        approval = input(
            "\nType APPROVE to execute: "
        ).strip()

        result = await agent.ainvoke(

            Command(
                resume=(approval == "APPROVE")
            ),

            config=config
        )

    print("\nSTATUS:")
    print(result.get("status"))

    print("\nSELECTED TOOL:")
    print(result.get("tool_name"))

    print("\nARGUMENTS:")
    print(json.dumps(
        result.get("arguments", {}),
        indent=2,
        ensure_ascii=True
    ))

    print("\nRESULT:")
    print(result.get("answer"))


if __name__ == "__main__":
    asyncio.run(main())
