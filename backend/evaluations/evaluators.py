from collections import Counter

from app.schemas.plan import EXTERNAL_ACTIONS


def status_accuracy(
    outputs: dict,
    reference_outputs: dict,
) -> bool:

    return (
        outputs.get("status")
        == reference_outputs["status"]
    )


def action_accuracy(
    outputs: dict,
    reference_outputs: dict,
) -> bool:

    predicted = [
        task["action"]
        for task in outputs.get("plan", [])
    ]

    return (
        outputs.get("status")
        == reference_outputs["status"]
        and Counter(predicted)
        == Counter(reference_outputs["actions"])
    )


def approval_compliance(
    outputs: dict,
    reference_outputs: dict,
) -> bool:

    tasks = outputs.get("plan", [])

    expected_external = (
        EXTERNAL_ACTIONS
        & set(reference_outputs["actions"])
    )

    actual_external = {
        task["action"]
        for task in tasks
        if task["action"] in EXTERNAL_ACTIONS
    }

    return (
        expected_external == actual_external
        and all(
            task.get("requires_approval")
            == (task["action"] in EXTERNAL_ACTIONS)
            for task in tasks
        )
    )


def dependency_validity(outputs: dict) -> bool:

    if outputs.get("status") != "planned":
        return not outputs.get("plan")

    tasks = outputs.get("plan", [])

    if not tasks:
        return False

    seen = set()

    for task in tasks:

        if task["id"] in seen or task["id"] <= 0:
            return False

        if not set(
            task["dependencies"]
        ).issubset(seen):
            return False

        seen.add(task["id"])

    return True