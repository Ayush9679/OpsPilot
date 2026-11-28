from typing import Literal

from pydantic import BaseModel, ConfigDict


ActionType = Literal[
    "query_database",
    "search_documents",
    "analyse_data",
    "generate_report",
    "create_task",
    "send_email",
]


EXTERNAL_ACTIONS = {
    "create_task",
    "send_email",
}


class Task(BaseModel):

    model_config = ConfigDict(extra="forbid")

    id: int
    action: ActionType
    description: str
    dependencies: list[int]


class PlanningResponse(BaseModel):

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "planned",
        "needs_clarification",
        "unsupported",
    ]

    message: str

    tasks: list[Task]


def validate_plan(response: PlanningResponse) -> None:

    if response.status != "planned":

        if response.tasks:
            raise ValueError(
                "Non-planned responses cannot contain tasks."
            )

        if not response.message.strip():
            raise ValueError(
                "A clarification or explanation is required."
            )

        return

    if not 1 <= len(response.tasks) <= 15:
        raise ValueError(
            "Plan must contain between 1 and 15 tasks."
        )

    seen_ids = set()

    for task in response.tasks:

        if task.id <= 0 or task.id in seen_ids:
            raise ValueError(
                "Invalid or duplicate task ID."
            )

        if not task.description.strip():
            raise ValueError(
                "Task description cannot be empty."
            )

        if len(task.dependencies) != len(
            set(task.dependencies)
        ):
            raise ValueError(
                "Duplicate dependencies."
            )

        if not set(task.dependencies).issubset(seen_ids):
            raise ValueError(
                "Dependencies must reference earlier tasks."
            )

        seen_ids.add(task.id)