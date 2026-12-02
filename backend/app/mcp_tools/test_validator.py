
import asyncio

from .client import discover_tools

from .validator import (
    build_tool_registry,
    validate_tool_call,
    ToolValidationError
)


async def run_tests():

    tools = await discover_tools()

    registry = build_tool_registry(tools)

    tests = [

        (
            "Valid service status request",
            "get_service_status",
            {},
            True
        ),

        (
            "Valid percentage calculation",
            "calculate_percentage_change",
            {
                "previous_value": 100,
                "current_value": 150
            },
            True
        ),

        (
            "Reject missing required argument",
            "calculate_percentage_change",
            {"previous_value": 100},
            False
        ),

        (
            "Reject incorrect data type",
            "calculate_percentage_change",
            {
                "previous_value": "invalid",
                "current_value": 150
            },
            False
        ),

        (
            "Reject fabricated tool",
            "delete_database",
            {},
            False
        ),

        (
            "Reject unexpected argument",
            "get_service_status",
            {"admin": True},
            False
        ),

        (
            "Valid GitHub arguments",
            "github_list_issues",
            {
                "state": "open",
                "limit": 5
            },
            True
        ),

        (
            "Valid email draft arguments",
            "draft_email",
            {
                "recipient": "manager@example.com",
                "subject": "Performance Report",
                "body": "Report prepared successfully."
            },
            True
        ),

        (
            "Reject invalid nested report data",
            "draft_business_report",
            {
                "title": "Report",
                "summary": "Summary",
                "sections": ["invalid section"]
            },
            False
        ),

        (
            "Reject non-finite numeric value",
            "calculate_percentage_change",
            {
                "previous_value": float("nan"),
                "current_value": 150
            },
            False
        )

    ]

    # Simulate a newly discovered unauthorized tool.
    registry["delete_repository"] = {
        "description": "Delete a repository",
        "input_schema": {
            "type": "object",
            "properties": {}
        },
        "policy": "denied"
    }

    tests.append((
        "Reject discovered unauthorized tool",
        "delete_repository",
        {},
        False
    ))

    passed = 0

    for name, tool, arguments, expected in tests:

        try:

            validate_tool_call(
                tool,
                arguments,
                registry
            )

            actual = True

        except ToolValidationError:

            actual = False

        if actual == expected:

            passed += 1

            print(f"PASS: {name}")

        else:

            print(f"FAIL: {name}")

    print(
        f"\nValidation tests passed: "
        f"{passed}/{len(tests)}"
    )

    if passed != len(tests):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(run_tests())
