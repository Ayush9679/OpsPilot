from langgraph.types import Send

from app.graph.execution_state import ExecutionState


def supervisor_node(state: ExecutionState) -> dict:

    results = dict(state.get("results", {}))

    skipped = {}

    for task in state.get("plan", []):

        task_id = str(task["id"])

        if task_id in results:
            continue

        dependencies = [
            str(dep)
            for dep in task["dependencies"]
        ]

        failed_dependency = any(
            dep in results
            and results[dep]["status"] != "success"
            for dep in dependencies
        )

        if failed_dependency:

            outcome = {
                "task_id": task["id"],
                "action": task["action"],
                "status": "skipped",
                "detail": "A dependency did not succeed.",
                "data": {},
            }

            skipped[task_id] = outcome

            results[task_id] = outcome

    return {
        "results": skipped,
        "wave": state.get("wave", 0) + 1,
    }


def dispatch_tasks(state: ExecutionState):

    results = state.get("results", {})

    sends = []

    for task in state.get("plan", []):

        task_id = str(task["id"])

        if task_id in results:
            continue

        dependencies = [
            str(dep)
            for dep in task["dependencies"]
        ]

        ready = all(
            dep in results
            and results[dep]["status"] == "success"
            for dep in dependencies
        )

        if ready:

            sends.append(
                Send(
                    "worker",
                    {
                        "task": task,
                        "dependencies": {
                            dep: results[dep]
                            for dep in dependencies
                        },
                        "wave": state["wave"],
                    },
                )
            )

    return sends if sends else "finalize"