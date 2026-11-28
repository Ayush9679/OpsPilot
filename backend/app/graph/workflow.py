from langgraph.graph import StateGraph, START, END

from app.graph.state import AgentState
from app.agents.planner import planning_node

from app.graph.nodes import (
    validate_objective,
    validate_plan_node,
    finalize_node,
    route_after_input,
    route_after_validation,
)


def build_graph(planner_node=planning_node):

    builder = StateGraph(AgentState)

    builder.add_node(
        "validate_input", validate_objective
    )

    builder.add_node(
        "planner", planner_node
    )

    builder.add_node(
        "validate_plan", validate_plan_node
    )

    builder.add_node(
        "finalize", finalize_node
    )

    builder.add_edge(
        START, "validate_input"
    )

    builder.add_conditional_edges(
        "validate_input",
        route_after_input,
        {
            "planner": "planner",
            "finalize": "finalize",
        },
    )

    builder.add_edge(
        "planner", "validate_plan"
    )

    builder.add_conditional_edges(
        "validate_plan",
        route_after_validation,
        {
            "planner": "planner",
            "finalize": "finalize",
        },
    )

    builder.add_edge(
        "finalize", END
    )

    return builder.compile()


graph = build_graph()