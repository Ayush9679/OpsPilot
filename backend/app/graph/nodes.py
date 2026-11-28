from pydantic import ValidationError

from app.graph.state import AgentState
from app.schemas.plan import (
    PlanningResponse,
    EXTERNAL_ACTIONS,
    validate_plan,
)


MAX_ATTEMPTS = 3


def validate_objective(state: AgentState) -> dict:

    objective = state["objective"].strip()

    if not objective or len(objective) > 5000:

        return {
            "status": "failed",
            "error": "Invalid objective.",
            "message": (
                "Enter a non-empty objective "
                "of at most 5000 characters."
            ),
            "attempts": 0,
            "plan": [],
        }

    return {
        "objective": objective,
        "status": "pending",
        "attempts": 0,
        "error": "",
        "plan": [],
    }


def validate_plan_node(state: AgentState) -> dict:

    try:

        response = PlanningResponse.model_validate(
            state.get("draft")
        )

        validate_plan(response)

        plan = []

        for task in response.tasks:

            plan.append({
                **task.model_dump(),
                "requires_approval": (
                    task.action in EXTERNAL_ACTIONS
                ),
            })

        return {
            "status": response.status,
            "message": response.message,
            "plan": plan,
            "error": "",
        }

    except ValidationError:

        return {
            "status": "retry",
            "error": "Output does not match the required schema.",
            "plan": [],
        }

    except ValueError as error:

        return {
            "status": "retry",
            "error": str(error),
            "plan": [],
        }


def finalize_node(state: AgentState) -> dict:

    if state["status"] == "retry":

        return {
            "status": "failed",
            "message": (
                "Unable to generate a valid execution plan."
            ),
            "draft": None,
            "plan": [],
        }

    return {"draft": None}


def route_after_input(state: AgentState) -> str:

    if state["status"] == "failed":
        return "finalize"

    return "planner"


def route_after_validation(state: AgentState) -> str:

    if (
        state["status"] == "retry"
        and state["attempts"] < MAX_ATTEMPTS
    ):
        return "planner"

    return "finalize"