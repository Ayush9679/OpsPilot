
from types import SimpleNamespace

from backend.app.agents.sql_agent.graph import (
    build_sql_agent,
    SQLDecision
)


class ControlledModel:

    def __init__(self):
        self.calls = 0

    def with_structured_output(self, *args, **kwargs):
        return self

    def invoke(self, messages):

        self.calls += 1

        if self.calls == 1:

            return SQLDecision(
                action="query",
                sql=(
                    "SELECT nonexistent_column "
                    "FROM business.products"
                ),
                reason="Simulated incorrect SQL"
            )

        if self.calls == 2:

            return SQLDecision(
                action="query",
                sql=(
                    "SELECT COUNT(*) "
                    "FROM business.products"
                ),
                reason="Corrected SQL"
            )

        return SimpleNamespace(
            content="There are 8 products."
        )


if __name__ == "__main__":

    agent = build_sql_agent(
        llm=ControlledModel()
    )

    result = agent.invoke({
        "question": "How many products exist?",
        "attempts": 0,
        "history": [],
        "status": "started"
    })

    assert result["status"] == "success"

    assert result["attempts"] == 2

    assert result["history"][0]["success"] is False

    assert result["history"][1]["success"] is True

    assert result["result"]["rows"] == [[8]]

    print("PASS: Incorrect first query rejected")
    print("PASS: LangGraph retry routing")
    print("PASS: Corrected query executed")
    print("PASS: Expected database result returned")
    print("Self-correction tests passed: 4/4")
