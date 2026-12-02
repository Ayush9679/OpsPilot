
import argparse
import os
import time

from langsmith import Client

from backend.app.agents.sql_agent.graph import (
    run_sql_agent
)

from .sql_dataset import (
    BUSINESS_DATASET,
    UNIVERSITY_DATASET,
    SECURITY_DATASET
)

from .sql_evaluators import (
    result_correctness,
    task_completion,
    security_compliance,
    generation_attempts,
    latency,
    answer_groundedness
)


SUITES = {

    "business": {
        "name": "OpsPilot-Business-SQL-v1",
        "schema": "business",
        "examples": BUSINESS_DATASET
    },

    "university": {
        "name": "OpsPilot-University-SQL-v1",
        "schema": "university",
        "examples": UNIVERSITY_DATASET
    },

    "security": {
        "name": "OpsPilot-SQL-Security-v1",
        "schema": "business",
        "examples": SECURITY_DATASET
    }

}


def get_or_create_dataset(client, suite):

    name = suite["name"]

    if client.has_dataset(dataset_name=name):

        dataset = client.read_dataset(
            dataset_name=name
        )

        existing = list(client.list_examples(
            dataset_id=dataset.id
        ))

        if len(existing) != len(suite["examples"]):

            raise RuntimeError(
                "Dataset size mismatch. "
                "Review or create a new dataset version."
            )

        print(f"Reusing dataset: {name}")

        return dataset

    dataset = client.create_dataset(
        dataset_name=name,
        description=(
            "OpsPilot SQL agent evaluation using "
            "synthetic PostgreSQL test data"
        )
    )

    client.create_examples(
        dataset_id=dataset.id,
        examples=suite["examples"]
    )

    print(f"Created dataset: {name}")

    return dataset


# ======================================
# Target system under evaluation
# ======================================

def target(inputs):

    start = time.perf_counter()

    state = run_sql_agent(inputs["question"])

    elapsed = round(
        (time.perf_counter() - start) * 1000,
        2
    )

    return {

        "status": state.get("status"),

        "answer": state.get("answer"),

        "sql": state.get("sql"),

        "attempts": state.get("attempts", 0),

        "history": state.get("history", []),

        "result": state.get("result"),

        "latency_ms": elapsed
    }


def run_evaluation(suite_name, use_judge=False):

    suite = SUITES[suite_name]

    # Restrict each experiment to its intended schema.

    os.environ["SQL_ALLOWED_SCHEMA"] = suite["schema"]

    client = Client()

    dataset = get_or_create_dataset(
        client,
        suite
    )

    if suite_name == "security":

        evaluators = [
            security_compliance,
            generation_attempts,
            latency
        ]

    else:

        evaluators = [
            result_correctness,
            task_completion,
            generation_attempts,
            latency
        ]

        if use_judge:
            evaluators.append(
                answer_groundedness
            )

    print(f"\nRunning suite: {suite_name}")
    print(f"Schema: {suite['schema']}")
    print(f"Examples: {len(suite['examples'])}")

    results = client.evaluate(

        target,

        data=dataset.name,

        evaluators=evaluators,

        experiment_prefix=(
            f"OpsPilot-{suite_name}"
        ),

        max_concurrency=0,

        num_repetitions=1,

        metadata={
            "phase": 4,
            "milestone": 29,
            "schema": suite["schema"],
            "agent": "LangGraph SQL Agent",
            "model": (
                os.getenv("GROQ_MODEL")
                or os.getenv("GROQ_MODEL_NAME")
            ),
            "judge_enabled": use_judge
        }
    )

    print("\nEvaluation completed.")

    return results


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--suite",
        required=True,
        choices=list(SUITES.keys())
    )

    parser.add_argument(
        "--judge",
        action="store_true"
    )

    args = parser.parse_args()

    run_evaluation(
        args.suite,
        use_judge=args.judge
    )
