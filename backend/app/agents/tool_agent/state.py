
from typing import Any, TypedDict


class ToolAgentState(TypedDict, total=False):

    question: str

    registry: dict[str, Any]

    tool_name: str

    arguments: dict[str, Any]

    policy: str

    approved: bool

    result: Any

    status: str

    error: str

    answer: str
