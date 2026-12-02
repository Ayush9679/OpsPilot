
from typing import Any, TypedDict


class SQLAgentState(TypedDict, total=False):

    # Original user request
    question: str

    # Dynamically discovered database structure
    schema_context: str

    # Generated SQL statement
    sql: str

    # SQL generation attempts
    attempts: int

    # Actual database execution result
    result: dict[str, Any]

    # Error feedback for self-correction
    error: str

    # Final natural language response
    answer: str

    # Current workflow status
    status: str

    # History of generation attempts
    history: list[dict[str, Any]]
