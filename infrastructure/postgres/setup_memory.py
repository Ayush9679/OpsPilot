
from pathlib import Path

import psycopg
from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[2]


def setup_memory():

    config = dotenv_values(ROOT / ".env")

    admin_url = config.get("ADMIN_DATABASE_URL")

    if not admin_url:
        raise RuntimeError(
            "ADMIN_DATABASE_URL is missing"
        )

    with psycopg.connect(
        admin_url,
        connect_timeout=10
    ) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS
            opspilot_knowledge.conversation_turns (

                turn_id TEXT PRIMARY KEY,

                organization_id TEXT NOT NULL,

                user_id TEXT NOT NULL,

                session_id TEXT NOT NULL,

                document_id TEXT NOT NULL,

                question TEXT NOT NULL,

                answer TEXT NOT NULL,

                status TEXT NOT NULL
                    CHECK (
                        status IN (
                            'success',
                            'insufficient_evidence'
                        )
                    ),

                created_at TIMESTAMPTZ NOT NULL
                    DEFAULT NOW()
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_conversation_scope

            ON opspilot_knowledge.conversation_turns
            (
                organization_id,
                user_id,
                session_id,
                document_id,
                created_at DESC
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS
            opspilot_knowledge.organization_memory (

                organization_id TEXT NOT NULL,

                memory_key TEXT NOT NULL,

                memory_value TEXT NOT NULL,

                created_by TEXT NOT NULL,

                created_at TIMESTAMPTZ NOT NULL
                    DEFAULT NOW(),

                PRIMARY KEY (
                    organization_id,
                    memory_key
                )
            )
        """)

        conn.execute("""
            REVOKE ALL ON

                opspilot_knowledge.conversation_turns,

                opspilot_knowledge.organization_memory

            FROM PUBLIC, opspilot_reader
        """)

        conn.execute("""
            GRANT SELECT, INSERT ON

                opspilot_knowledge.conversation_turns,

                opspilot_knowledge.organization_memory

            TO opspilot_knowledge
        """)

        for table in [
            "conversation_turns",
            "organization_memory"
        ]:

            allowed = conn.execute(
                """
                SELECT has_table_privilege(
                    'opspilot_reader',
                    %s,
                    'SELECT'
                )
                """,
                (f"opspilot_knowledge.{table}",)
            ).fetchone()[0]

            if allowed:
                raise RuntimeError(
                    "SQL reader has memory access"
                )

    print("PASS: Conversation memory table")
    print("PASS: Organization memory table")
    print("PASS: Restricted memory permissions")
    print("Memory database setup completed")


if __name__ == "__main__":

    setup_memory()
