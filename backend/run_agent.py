import json

from app.graph.workflow import graph


def main():

    objective = input(
        "\nEnter your business objective: "
    )

    result = graph.invoke(
        {"objective": objective},
        config={"recursion_limit": 20},
    )

    print("\nOpsPilot Execution Plan\n")

    print(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()