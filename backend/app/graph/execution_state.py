from typing import Annotated, TypedDict, NotRequired


def merge_results(
    existing: dict,
    incoming: dict,
) -> dict:

    return {
        **existing,
        **incoming,
    }


class ExecutionState(TypedDict):

    objective: str

    planning_status: NotRequired[str]

    execution_status: NotRequired[str]

    message: NotRequired[str]

    plan: NotRequired[list[dict]]

    results: Annotated[
        dict[str, dict],
        merge_results,
    ]

    wave: NotRequired[int]


class WorkerState(TypedDict):

    task: dict

    dependencies: dict

    wave: int

    outcome: NotRequired[dict]