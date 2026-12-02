import json


def query_database(task, dependencies):

    return {
        "source": "synthetic_demo_fixture",
        "sales": [1200, 1500, 900, 2400],
        "currency": "INR",
    }


def search_documents(task, dependencies):

    return {
        "source": "synthetic_demo_fixture",
        "documents": [
            "Monthly sales reports require review.",
            "External communications require approval.",
        ],
    }


def analyse_data(task, dependencies):

    sales = []

    for result in dependencies.values():

        sales.extend(
            result["data"].get("sales", [])
        )

    if not sales:
        raise ValueError("No sales data available.")

    return {
        "source": "synthetic_demo_fixture",
        "total_sales": sum(sales),
        "average_sales": sum(sales) / len(sales),
        "transactions": len(sales),
    }


def generate_report(task, dependencies):

    if not dependencies:
        raise ValueError("No evidence available.")

    evidence = {
        task_id: result["data"]
        for task_id, result in dependencies.items()
    }

    return {
        "source": "synthetic_demo_fixture",
        "report": (
            "# OpsPilot Demo Business Report\n\n"
            + json.dumps(evidence, indent=2)
        ),
    }


def demo_handlers():

    return {
        "query_database": query_database,
        "search_documents": search_documents,
        "analyse_data": analyse_data,
        "generate_report": generate_report,
    }