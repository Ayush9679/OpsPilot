from typing import TypedDict, NotRequired, Literal


WorkflowStatus = Literal[
    "pending",
    "planning",
    "planned",
    "needs_clarification",
    "unsupported",
    "retry",
    "failed",
]


class AgentState(TypedDict):

    objective: str

    status: NotRequired[WorkflowStatus]

    draft: NotRequired[dict | None]

    plan: NotRequired[list[dict]]

    attempts: NotRequired[int]

    error: NotRequired[str]

    message: NotRequired[str]