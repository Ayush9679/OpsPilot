from langgraph.graph import StateGraph, START, END

from app.graph.execution_state import (
    ExecutionState,
    WorkerState,
)

from app.graph.workflow import graph as planning_graph

from app.agents.supervisor import (
    supervisor_node,
    dispatch_tasks,
)

from app.agents.workers.factory import build_worker

from app.tools.registry import (
    ToolRegistry,
    ACTION_OWNERS,
)


def build_execution_graph(
    planner=planning_graph.invoke,
    handlers=None,
):

    registry = ToolRegistry(handlers)

    workers = {
        name: build_worker(name, registry)
        for name in set(ACTION_OWNERS.values())
    }

    def plan_objective(state: ExecutionState):

        result = planner({
            "objective": state["objective"]
        })

        return {
            "planning_status": result["status"],
            "plan": result.get("plan", []),
            "message": result.get("message", ""),
            "wave": 0,
        }

    def route_after_planning(state: ExecutionState):

        if state["planning_status"] == "planned":
            return "supervisor"

        return "finalize"

    def worker_node(state: WorkerState):

        action = state["task"]["action"]

        agent_name = registry.get_agent(action)

        worker = workers[agent_name]

        output = worker.invoke(state)

        result = output["outcome"]

        return {
            "results": {
                str(result["task_id"]): result
            }
        }

    def finalize_execution(state: ExecutionState):

        if state["planning_status"] != "planned":
            return {
                "execution_status": "not_planned"
            }

        results = state.get("results", {})

        plan = state.get("plan", [])

        statuses = [
            result["status"]
            for result in results.values()
        ]

        if "failed" in statuses:
            status = "failed"

        elif "blocked" in statuses:
            status = "blocked"

        elif (
            plan
            and len(results) == len(plan)
            and all(s == "success" for s in statuses)
        ):
            status = "completed"

        else:
            status = "failed"

        return {
            "execution_status": status,
        }

    builder = StateGraph(ExecutionState)

    builder.add_node("planning", plan_objective)

    builder.add_node("supervisor", supervisor_node)

    builder.add_node("worker", worker_node)

    builder.add_node("finalize", finalize_execution)

    builder.add_edge(START, "planning")

    builder.add_conditional_edges(
        "planning",
        route_after_planning,
        {
            "supervisor": "supervisor",
            "finalize": "finalize",
        },
    )

    builder.add_conditional_edges(
        "supervisor",
        dispatch_tasks,
        ["worker", "finalize"],
    )

    builder.add_edge(
        "worker",
        "supervisor",
    )

    builder.add_edge(
        "finalize",
        END,
    )

    return builder.compile()