
import argparse
import json
import os

from pathlib import Path
from uuid import uuid4
from contextlib import contextmanager

import psycopg

from psycopg.rows import dict_row
from dotenv import load_dotenv

from langgraph.checkpoint.postgres import (
    PostgresSaver
)

from langgraph.types import Command

from .graph import build_tool_agent


ROOT = Path(__file__).resolve().parents[4]

load_dotenv(ROOT / ".env")


@contextmanager
def open_checkpointer():

    url = os.getenv("CHECKPOINT_DATABASE_URL")

    if not url:
        raise RuntimeError(
            "Checkpoint database URL missing"
        )

    with psycopg.connect(
        url,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
        connect_timeout=10
    ) as conn:

        conn.execute("""
            SET search_path TO
            opspilot_checkpoints, pg_catalog
        """)

        identity = conn.execute("""
            SELECT
                current_user AS role,
                current_schema() AS schema
        """).fetchone()

        if identity["role"] != "opspilot_checkpoint":
            raise RuntimeError(
                "Unexpected checkpoint role"
            )

        if identity["schema"] != "opspilot_checkpoints":
            raise RuntimeError(
                "Unexpected checkpoint schema"
            )

        yield PostgresSaver(conn)


def initialize_checkpoints():

    with open_checkpointer() as saver:

        saver.setup()

    print("PASS: LangGraph checkpoint migrations")


def graph_config(thread_id):

    return {

        "configurable": {
            "thread_id": thread_id
        },

        "run_name": "OpsPilot-Persistent-Tool-Agent",

        "recursion_limit": 20,

        "tags": [
            "opspilot",
            "phase-7",
            "persistent-checkpoint"
        ]
    }


def create_persistent_agent(
    saver,
    llm=None,
    approval_guard=None
):

    return build_tool_agent(
        llm=llm,
        checkpointer=saver,
        synchronous=True,
        approval_guard=approval_guard
    )


def pending_approvals(snapshot):

    return [

        interrupt.value

        for task in snapshot.tasks

        if task.name == "request_approval"

        for interrupt in task.interrupts
    ]


def reject_pending(agent, config):

    snapshot = agent.get_state(config)

    if not pending_approvals(snapshot):

        raise RuntimeError(
            "No pending approval exists"
        )

    return agent.invoke(
        Command(resume=False),
        config=config
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=["setup", "start", "inspect", "reject"]
    )

    parser.add_argument(
        "--thread-id"
    )

    args = parser.parse_args()

    if args.command == "setup":

        initialize_checkpoints()

        return

    with open_checkpointer() as saver:

        agent = create_persistent_agent(saver)

        if args.command == "start":

            thread_id = uuid4().hex

            config = graph_config(thread_id)

            question = (
                "Generate a PDF report titled "
                "Checkpoint Test. Use the summary "
                "Synthetic checkpoint test. "
                "Include one section with heading "
                "Overview and content Test data."
            )

            result = agent.invoke(
                {
                    "question": question,
                    "status": "started",
                    "approved": False
                },
                config=config
            )

            snapshot = agent.get_state(config)

            print("THREAD_ID:", thread_id)

            print("STATUS:", result.get("status"))

            print(json.dumps(
                pending_approvals(snapshot),
                indent=2,
                default=str
            ))

            print("Checkpoint retained in PostgreSQL")

            return

        if not args.thread_id:
            parser.error("--thread-id is required")

        config = graph_config(args.thread_id)

        if args.command == "inspect":

            snapshot = agent.get_state(config)

            print("STATUS:", snapshot.values.get("status"))

            print("NEXT NODES:", snapshot.next)

            print("PENDING APPROVAL:")

            print(json.dumps(
                pending_approvals(snapshot),
                indent=2,
                default=str
            ))

        elif args.command == "reject":

            result = reject_pending(agent, config)

            print("STATUS:", result.get("status"))

            print("ANSWER:", result.get("answer"))


if __name__ == "__main__":

    main()
