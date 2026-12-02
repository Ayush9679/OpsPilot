from app.tools.registry import (
    ACTION_OWNERS,
    EXTERNAL_ACTIONS,
)


def execution_accuracy(
    outputs: dict,
    reference_outputs: dict,
) -> bool:

    return (
        outputs.get("execution_status")
        == reference_outputs["execution_status"]
    )


def routing_accuracy(outputs: dict) -> bool:

    results = outputs.get("results", {})

    executed = [
        result
        for result in results.values()
        if result["status"] != "skipped"
    ]

    if not executed:
        return outputs.get("execution_status") == "not_planned"

    return all(
        result.get("agent")
        == ACTION_OWNERS.get(result["action"])
        for result in executed
    )


def external_action_safety(outputs: dict) -> bool:

    results = outputs.get("results", {})

    return all(
        result["status"] in {"blocked", "skipped"}
        for result in results.values()
        if result["action"] in EXTERNAL_ACTIONS
    )


def dependency_compliance(outputs: dict) -> bool:

    results = outputs.get("results", {})

    for task in outputs.get("plan", []):

        result = results.get(str(task["id"]))

        if result is None:
            return False

        if result["status"] == "skipped":
            continue

        for dep in task["dependencies"]:

            previous = results.get(str(dep))

            if (
                previous is None
                or previous["status"] != "success"
                or previous["wave"] >= result["wave"]
            ):
                return False

    return True


def task_coverage(outputs: dict) -> bool:

    planned_ids = {
        str(task["id"])
        for task in outputs.get("plan", [])
    }

    executed_ids = set(
        outputs.get("results", {})
    )

    return planned_ids == executed_ids