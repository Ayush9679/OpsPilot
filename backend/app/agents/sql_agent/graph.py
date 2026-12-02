
import json
import os

from typing import Literal

from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END

from ...sql_engine.introspection import get_schema_context
from ...sql_engine.executor import execute_sql

from .state import SQLAgentState
from .prompts import (
    SQL_GENERATION_PROMPT,
    ANSWER_GENERATION_PROMPT
)


MAX_ATTEMPTS = int(
    os.getenv("SQL_AGENT_MAX_ATTEMPTS", "3")
)


class SQLDecision(BaseModel):

    action: Literal["query", "unsupported"]

    sql: str = Field(
        description="Generated SQL or an empty string"
    )

    reason: str = Field(
        description="Short explanation of the decision"
    )


def get_llm():

    model = (
        os.getenv("GROQ_MODEL")
        or os.getenv("GROQ_MODEL_NAME")
    )

    if not model:
        raise RuntimeError(
            "GROQ_MODEL is not configured"
        )

    return ChatGroq(
        model=model,
        temperature=0,
        timeout=float(
            os.getenv("SQL_AGENT_MODEL_TIMEOUT", "30")
        ),
        max_retries=1
    )


def build_sql_agent(llm=None):

    if not 1 <= MAX_ATTEMPTS <= 5:
        raise ValueError("Invalid SQL agent retry limit")

    llm = llm if llm is not None else get_llm()

    sql_generator = llm.with_structured_output(
        SQLDecision,
        method="function_calling"
    )

    # ======================================
    # NODE 1: Dynamic schema discovery
    # ======================================

    def discover_database(state: SQLAgentState):

        try:

            schema_context = get_schema_context()

            if not json.loads(schema_context)["tables"]:
                return {
                    "status": "failed",
                    "error": "No authorized tables found"
                }

            return {
                "schema_context": schema_context,
                "attempts": 0,
                "history": [],
                "error": "",
                "status": "schema_discovered"
            }

        except Exception:

            return {
                "status": "failed",
                "error": "Database schema discovery failed"
            }

    # ======================================
    # NODE 2: Generate SQL using Groq
    # ======================================

    def generate_sql(state: SQLAgentState):

        attempt = state.get("attempts", 0) + 1

        context = {
            "question": state["question"],
            "database_metadata": json.loads(
                state["schema_context"]
            ),
            "previous_attempts": state.get("history", []),
            "previous_error": state.get("error", "")
        }

        try:

            decision = sql_generator.invoke([
                ("system", SQL_GENERATION_PROMPT),
                ("human", json.dumps(context, default=str))
            ])

        except Exception as error:

            return {
                "attempts": attempt,
                "status": "failed",
                "error": (
                    "SQL generation failed: "
                    + type(error).__name__
                )
            }

        if decision.action == "unsupported":

            return {
                "attempts": attempt,
                "sql": "",
                "status": "unsupported",
                "error": decision.reason
            }

        query = decision.sql.strip()

        previous_queries = {
            item["sql"].strip()
            for item in state.get("history", [])
        }

        if not query or query in previous_queries:

            return {
                "attempts": attempt,
                "status": "failed",
                "error": "Empty or repeated SQL generation"
            }

        return {
            "sql": query,
            "attempts": attempt,
            "error": "",
            "status": "sql_generated"
        }

    # ======================================
    # NODE 3: Secure SQL execution
    # ======================================

    def execute_query(state: SQLAgentState):

        result = execute_sql(state["sql"])

        # Normalize dates, decimals and other
        # PostgreSQL values for graph serialization.

        result = json.loads(
            json.dumps(result, default=str)
        )

        history = list(state.get("history", []))

        history.append({
            "attempt": state["attempts"],
            "sql": state["sql"],
            "success": result["success"],
            "error": result.get("error"),
            "sqlstate": result.get("sqlstate")
        })

        if result["success"]:

            return {
                "result": result,
                "history": history,
                "status": "execution_success",
                "error": ""
            }

        return {
            "result": result,
            "history": history,
            "status": "execution_failed",
            "error": (
                f"{result.get('error_type')}: "
                f"{result.get('error')}; "
                f"SQLSTATE={result.get('sqlstate')}"
            )
        }

    # ======================================
    # NODE 4: Generate grounded answer
    # ======================================

    def generate_answer(state: SQLAgentState):

        result = state["result"]

        context = {
            "question": state["question"],
            "executed_sql": result["query"],
            "columns": result["columns"],
            "rows": result["rows"],
            "row_count": result["row_count"],
            "truncated": result["truncated"]
        }

        payload = json.dumps(
            context,
            default=str,
            ensure_ascii=False
        )

        # Avoid sending unexpectedly large query
        # results to the model.

        if len(payload) > 60000:

            return {
                "status": "answer_failed",
                "answer": (
                    "Query succeeded, but the result is "
                    "too large to summarize safely."
                )
            }

        try:

            response = llm.invoke([
                ("system", ANSWER_GENERATION_PROMPT),
                ("human", payload)
            ])

            answer = response.content

            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Empty model response")

            if result["truncated"]:
                answer += (
                    "\nNote: Query results were truncated."
                )

            return {
                "answer": answer,
                "status": "success",
                "error": ""
            }

        except Exception:

            return {
                "status": "answer_failed",
                "answer": (
                    "The SQL query succeeded, but "
                    "answer generation failed."
                )
            }

    # ======================================
    # NODE 5: Handle terminal failure
    # ======================================

    def handle_failure(state: SQLAgentState):

        if state.get("status") == "unsupported":

            return {
                "answer": (
                    "I cannot safely answer this question "
                    "using the authorized database. "
                    + state.get("error", "")
                )
            }

        return {
            "status": "failed",
            "answer": (
                "Unable to complete the database request. "
                + state.get("error", "")
            )
        }

    # ======================================
    # Conditional routing
    # ======================================

    def route_after_discovery(state):

        if state["status"] == "schema_discovered":
            return "generate"

        return "fail"


    def route_after_generation(state):

        if state["status"] == "sql_generated":
            return "execute"

        return "fail"


    def route_after_execution(state):

        if state["status"] == "execution_success":
            return "answer"

        result = state.get("result", {})

        recoverable = (
            result.get("error_type") == "validation_error"
            or (
                result.get("error_type") == "database_error"
                and result.get("sqlstate") in {
                    "42601",  # Syntax error
                    "42703",  # Undefined column
                    "42P01",  # Undefined table
                    "42883",  # Undefined function
                    "42803",  # Grouping error
                    "42804",  # Datatype mismatch
                    "42702"   # Ambiguous column
                }
            )
        )

        if (
            recoverable
            and state["attempts"] < MAX_ATTEMPTS
        ):
            return "retry"

        return "fail"

    # ======================================
    # Construct LangGraph workflow
    # ======================================

    workflow = StateGraph(SQLAgentState)

    workflow.add_node(
        "discover_schema",
        discover_database
    )

    workflow.add_node(
        "generate_sql",
        generate_sql
    )

    workflow.add_node(
        "execute_query",
        execute_query
    )

    workflow.add_node(
        "generate_answer",
        generate_answer
    )

    workflow.add_node(
        "handle_failure",
        handle_failure
    )

    workflow.add_edge(
        START,
        "discover_schema"
    )

    workflow.add_conditional_edges(
        "discover_schema",
        route_after_discovery,
        {
            "generate": "generate_sql",
            "fail": "handle_failure"
        }
    )

    workflow.add_conditional_edges(
        "generate_sql",
        route_after_generation,
        {
            "execute": "execute_query",
            "fail": "handle_failure"
        }
    )

    workflow.add_conditional_edges(
        "execute_query",
        route_after_execution,
        {
            "answer": "generate_answer",
            "retry": "generate_sql",
            "fail": "handle_failure"
        }
    )

    workflow.add_edge(
        "generate_answer",
        END
    )

    workflow.add_edge(
        "handle_failure",
        END
    )

    return workflow.compile()


# ======================================
# Public SQL agent interface
# ======================================

def run_sql_agent(question: str):

    if not isinstance(question, str):
        raise ValueError("Question must be a string")

    if not question.strip():
        raise ValueError("Question cannot be empty")

    if len(question) > 4000:
        raise ValueError("Question is too long")

    agent = build_sql_agent()

    return agent.invoke(
        {
            "question": question.strip(),
            "attempts": 0,
            "history": [],
            "status": "started"
        },
        config={
            "recursion_limit": 25,
            "run_name": "OpsPilot-SQL-Agent",
            "tags": [
                "opspilot",
                "sql-agent",
                "phase-4"
            ]
        }
    )


if __name__ == "__main__":

    question = input(
        "\nAsk OpsPilot: "
    )

    result = run_sql_agent(question)

    print("\nSTATUS:")
    print(result.get("status"))

    print("\nGENERATED SQL:")
    print(result.get("sql", "No SQL generated"))

    print("\nANSWER:")
    print(result.get("answer"))

    print("\nATTEMPTS:")
    print(result.get("attempts"))

    print("\nEXECUTION HISTORY:")
    print(json.dumps(
        result.get("history", []),
        indent=2,
        default=str
    ))
