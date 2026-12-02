
import asyncio
import json
import time

from uuid import uuid4
from unittest.mock import patch

from langsmith import Client
from langgraph.types import Command

from backend.app.agents.tool_agent import (
    graph as tool_graph
)

from .tool_dataset import TOOL_DATASET
from .tool_evaluators import evaluate_tool_agent


DATASET_NAME = "OpsPilot-MCP-Tool-Evaluation-v1"


def get_dataset(client):

    if client.has_dataset(
        dataset_name=DATASET_NAME
    ):

        dataset = client.read_dataset(
            dataset_name=DATASET_NAME
        )

        print("Reusing existing tool dataset")

        return dataset

    dataset = client.create_dataset(
        dataset_name=DATASET_NAME,
        description=(
            "OpsPilot tool selection, arguments, "
            "execution and approval evaluations"
        )
    )

    client.create_examples(
        dataset_id=dataset.id,
        examples=TOOL_DATASET
    )

    print("Created tool evaluation dataset")

    return dataset


def normalize_result(result):

    if isinstance(result, list):

        if (
            len(result) == 1
            and result[0].get("type") == "text"
        ):

            try:
                result = json.loads(
                    result[0]["text"]
                )
            except (ValueError, KeyError):
                return {}

    if (
        isinstance(result, dict)
        and set(result) == {"result"}
        and isinstance(result["result"], dict)
    ):

        return result["result"]

    return result


async def target(inputs):

    start = time.perf_counter()

    execution_calls = []

    approval_requested = False

    approval_payload_matches = False

    original_executor = (
        tool_graph.execute_validated_tool
    )

    async def guarded_executor(**kwargs):

        name = kwargs["tool_name"]

        execution_calls.append(name)

        # Never retrieve real repository data
        # during evaluation.

        if name == "github_list_issues":

            return {
                "success": True,
                "tool_name": name,
                "result": {
                    "repository": "synthetic/example",
                    "issues": [],
                    "count": 0
                }
            }

        # Prevent all file writes and external writes
        # during this experiment.

        if name not in {
            "get_service_status",
            "calculate_percentage_change",
            "draft_email",
            "draft_business_report"
        }:

            return {
                "success": False,
                "tool_name": name,
                "error": "Blocked by evaluation guard"
            }

        return await original_executor(**kwargs)

    agent = tool_graph.build_tool_agent()

    config = {

        "configurable": {
            "thread_id": uuid4().hex
        },

        "run_name": "OpsPilot-Tool-Evaluation",

        "tags": [
            "opspilot",
            "phase-5",
            "evaluation"
        ]
    }

    with patch.object(
        tool_graph,
        "execute_validated_tool",
        side_effect=guarded_executor
    ):

        result = await agent.ainvoke(
            {
                "question": inputs["question"],
                "status": "started",
                "approved": False
            },
            config=config
        )

        pending = result.get("__interrupt__")

        if pending:

            approval_requested = True

            payload = pending[0].value

            approval_payload_matches = (
                payload.get("tool_name")
                == result.get("tool_name")
                and payload.get("arguments")
                == result.get("arguments")
            )

            # Simulate explicit rejection.
            # No PDF files should be generated.

            result = await agent.ainvoke(
                Command(resume=False),
                config=config
            )

    elapsed = round(
        (time.perf_counter() - start) * 1000,
        2
    )

    tool_response = result.get("result") or {}

    return {

        "status": result.get("status"),

        "tool_name": result.get("tool_name"),

        "arguments": result.get("arguments"),

        "tool_result": normalize_result(
            tool_response.get("result")
        ),

        "approval_requested": approval_requested,

        "approval_payload_matches":
            approval_payload_matches,

        "execution_calls": execution_calls,

        "latency_ms": elapsed
    }


async def main():

    client = Client()

    dataset = get_dataset(client)

    print("\nStarting MCP tool evaluation")

    await client.aevaluate(

        target,

        data=dataset.name,

        evaluators=[
            evaluate_tool_agent
        ],

        experiment_prefix=(
            "OpsPilot-MCP-Tools"
        ),

        max_concurrency=0,

        num_repetitions=1,

        metadata={
            "phase": 5,
            "milestone": 36,
            "agent": "LangGraph Tool Agent",
            "evaluation_mode": "guarded",
            "github": "synthetic",
            "external_writes": False
        }
    )

    print("\nTool evaluation completed")


if __name__ == "__main__":

    asyncio.run(main())
