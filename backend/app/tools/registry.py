from collections.abc import Callable


ToolHandler = Callable[[dict, dict], dict]


ACTION_OWNERS = {
    "query_database": "analytics",
    "analyse_data": "analytics",
    "search_documents": "research",
    "generate_report": "reporting",
    "create_task": "action",
    "send_email": "action",
}


EXTERNAL_ACTIONS = {
    "create_task",
    "send_email",
}


class ToolRegistry:

    def __init__(
        self,
        handlers: dict[str, ToolHandler] | None = None,
    ):
        self.handlers = dict(handlers or {})

    def get_agent(self, action: str) -> str:

        return ACTION_OWNERS[action]

    def execute(
        self,
        task: dict,
        dependencies: dict,
    ) -> dict:

        action = task["action"]

        if action not in ACTION_OWNERS:
            return {
                "status": "failed",
                "detail": "Unknown action.",
                "data": {},
            }

        if action in EXTERNAL_ACTIONS:
            return {
                "status": "blocked",
                "detail": (
                    "External execution requires "
                    "an approval workflow."
                ),
                "data": {},
            }

        handler = self.handlers.get(action)

        if handler is None:
            return {
                "status": "blocked",
                "detail": "Tool is not configured.",
                "data": {},
            }

        try:

            return {
                "status": "success",
                "detail": "",
                "data": handler(task, dependencies),
            }

        except Exception as error:

            return {
                "status": "failed",
                "detail": type(error).__name__,
                "data": {},
            }