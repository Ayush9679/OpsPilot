from langsmith import Client

from app.core.config import get_settings
from app.graph.workflow import graph

from evaluations.dataset import (
    DATASET_NAME,
    EXAMPLES,
)

from evaluations.evaluators import (
    status_accuracy,
    action_accuracy,
    approval_compliance,
    dependency_validity,
)


def target(inputs: dict) -> dict:

    return graph.invoke(inputs)


def main():

    settings = get_settings()

    client = Client(
        api_key=(
            settings.langsmith_api_key
            .get_secret_value()
        )
    )

    if not client.has_dataset(
        dataset_name=DATASET_NAME
    ):

        dataset = client.create_dataset(
            dataset_name=DATASET_NAME,
            description="OpsPilot planning baseline.",
        )

        client.create_examples(
            dataset_id=dataset.id,
            examples=EXAMPLES,
        )

    client.evaluate(
        target,
        data=DATASET_NAME,
        evaluators=[
            status_accuracy,
            action_accuracy,
            approval_compliance,
            dependency_validity,
        ],
        experiment_prefix="opspilot-planner-baseline",
        max_concurrency=1,
        metadata={
            "model": settings.groq_model,
            "graph_version": "phase2-v1",
        },
    )


if __name__ == "__main__":
    main()