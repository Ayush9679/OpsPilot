import argparse
import json

from app.graph.execution_workflow import (
    build_execution_graph,
)

from app.tools.demo import demo_handlers


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use synthetic business data.",
    )

    args = parser.parse_args()

    handlers = (
        demo_handlers()
        if args.demo
        else {}
    )

    if args.demo:
        print("DEMO MODE: Synthetic data only.")

    graph = build_execution_graph(
        handlers=handlers
    )

    objective = input(
        "\nEnter business objective: "
    )

    result = graph.invoke(
        {
            "objective": objective,
            "results": {},
        },
        config={
            "recursion_limit": 80,
            "max_concurrency": 4,
        },
    )

    print(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()