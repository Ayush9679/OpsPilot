from langgraph.graph import StateGraph, START, END

from app.graph.execution_state import WorkerState
from app.tools.registry import ToolRegistry


def build_worker(
    agent_name: str,
    registry: ToolRegistry,
):

    def execute_task(state: WorkerState) -> dict:

        task = state["task"]

        result = registry.execute(
            task=task,
            dependencies=state["dependencies"],
        )

        return {
            "outcome": {
                "task_id": task["id"],
                "action": task["action"],
                "agent": agent_name,
                "wave": state["wave"],
                **result,
            }
        }

    builder = StateGraph(WorkerState)

    builder.add_node(
        f"{agent_name}_execute",
        execute_task,
    )

    builder.add_edge(
        START,
        f"{agent_name}_execute",
    )

    builder.add_edge(
        f"{agent_name}_execute",
        END,
    )

    return builder.compile(
        name=f"{agent_name}_worker"
    )