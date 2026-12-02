
import json

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry


class ToolValidationError(ValueError):
    pass


# Explicit authorization policy.
# Discovery does not automatically grant permission.

TOOL_POLICIES = {
    "get_service_status": "read_only",
    "calculate_percentage_change": "computation",
    "github_list_issues": "read_only",
    "draft_email": "draft_only",
    "draft_business_report": "draft_only",
    "export_pdf_report": "local_write"
}

MAX_ARGUMENT_BYTES = 300000


def build_tool_registry(discovered_tools):

    registry = {}

    for tool in discovered_tools:

        name = tool["name"]

        if name in registry:
            raise ToolValidationError(
                "Duplicate tool name detected"
            )

        registry[name] = {
            "description": tool["description"],
            "input_schema": tool["input_schema"],
            "policy": TOOL_POLICIES.get(
                name, "denied"
            )
        }

    return registry


def validate_tool_call(
    tool_name,
    arguments,
    registry
):

    if not isinstance(tool_name, str):
        raise ToolValidationError(
            "Invalid tool name"
        )

    if tool_name not in registry:
        raise ToolValidationError(
            "Unknown tool requested"
        )

    policy = TOOL_POLICIES.get(
        tool_name, "denied"
    )

    if policy == "denied":
        raise ToolValidationError(
            "Tool is not authorized"
        )

    if not isinstance(arguments, dict):
        raise ToolValidationError(
            "Arguments must be a JSON object"
        )

    if not all(
        isinstance(key, str)
        for key in arguments
    ):
        raise ToolValidationError(
            "Invalid argument keys"
        )

    try:

        payload = json.dumps(
            arguments,
            allow_nan=False,
            ensure_ascii=False
        ).encode("utf-8")

    except (TypeError, ValueError, RecursionError):

        raise ToolValidationError(
            "Arguments are not valid JSON"
        ) from None

    if len(payload) > MAX_ARGUMENT_BYTES:

        raise ToolValidationError(
            "Arguments exceed maximum size"
        )

    schema = registry[tool_name]["input_schema"]

    try:

        if schema.get("type") != "object":
            raise ToolValidationError(
                "Unsupported tool input schema"
            )

        # Reject unexpected top-level arguments.
        properties = schema.get("properties", {})

        unexpected = set(arguments) - set(properties)

        if unexpected:
            raise ToolValidationError(
                "Unexpected tool arguments"
            )

        Draft202012Validator.check_schema(schema)

        validator = Draft202012Validator(
            schema,
            format_checker=FormatChecker(),
            registry=Registry()
        )

        errors = list(
            validator.iter_errors(arguments)
        )

    except ToolValidationError:
        raise

    except Exception:

        raise ToolValidationError(
            "Tool schema validation failed"
        ) from None

    if errors:

        error = errors[0]

        location = ".".join(
            str(part) for part in error.path
        ) or "arguments"

        raise ToolValidationError(
            f"Invalid {location}: "
            f"failed {error.validator} validation"
        )

    return {
        "valid": True,
        "tool_name": tool_name,
        "arguments": json.loads(payload),
        "policy": policy
    }
