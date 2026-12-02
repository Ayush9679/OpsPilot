
import secrets

from pathlib import Path
from urllib.parse import (
    urlsplit,
    urlunsplit,
    quote
)

import psycopg
from psycopg import sql
from dotenv import dotenv_values, set_key


ROOT = Path(__file__).resolve().parents[2]

ENV_FILE = ROOT / ".env"

ROLE = "opspilot_knowledge"

SCHEMA = "opspilot_knowledge"


def setup_knowledge():

    config = dotenv_values(ENV_FILE)

    admin_url = config.get("ADMIN_DATABASE_URL")

    if not admin_url:
        raise RuntimeError(
            "ADMIN_DATABASE_URL is missing"
        )

    password = secrets.token_urlsafe(32)

    with psycopg.connect(
        admin_url,
        connect_timeout=10
    ) as conn:

        # Enable pgvector.

        conn.execute(
            """
            CREATE EXTENSION IF NOT EXISTS vector
            WITH SCHEMA public
            """
        )

        extension_schema = conn.execute(
            """
            SELECT n.nspname
            FROM pg_extension e
            JOIN pg_namespace n
                ON n.oid = e.extnamespace
            WHERE e.extname = 'vector'
            """
        ).fetchone()[0]

        if extension_schema != "public":
            raise RuntimeError(
                "Review existing pgvector schema"
            )

        existing = conn.execute(
            """
            SELECT 1 FROM pg_roles
            WHERE rolname = %s
            """,
            (ROLE,)
        ).fetchone()

        if existing:
            raise RuntimeError(
                "Knowledge role already exists. "
                "Review existing configuration."
            )

        # Create a restricted knowledge role.

        conn.execute(
            sql.SQL(
                """
                CREATE ROLE {}
                WITH LOGIN PASSWORD {}
                NOSUPERUSER
                NOCREATEDB
                NOCREATEROLE
                NOREPLICATION
                NOINHERIT
                """
            ).format(
                sql.Identifier(ROLE),
                sql.Literal(password)
            )
        )

        conn.execute(
            """
            CREATE SCHEMA IF NOT EXISTS
            opspilot_knowledge
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS
            opspilot_knowledge.chunks (

                chunk_id TEXT PRIMARY KEY,

                document_id TEXT NOT NULL,

                content TEXT NOT NULL,

                metadata JSONB NOT NULL,

                embedding_model TEXT NOT NULL,

                embedding public.vector(384)
                    NOT NULL,

                created_at TIMESTAMPTZ
                    DEFAULT NOW()
            )
            """
        )

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_knowledge_document
            ON opspilot_knowledge.chunks
            (document_id)
            """
        )

        conn.execute(
            """
            REVOKE ALL ON SCHEMA
            opspilot_knowledge
            FROM PUBLIC, opspilot_reader
            """
        )

        conn.execute(
            """
            REVOKE ALL ON
            opspilot_knowledge.chunks
            FROM PUBLIC, opspilot_reader
            """
        )

        database = conn.execute(
            "SELECT current_database()"
        ).fetchone()[0]

        conn.execute(
            sql.SQL(
                "GRANT CONNECT ON DATABASE {} TO {}"
            ).format(
                sql.Identifier(database),
                sql.Identifier(ROLE)
            )
        )

        conn.execute(
            """
            GRANT USAGE ON SCHEMA public
            TO opspilot_knowledge
            """
        )

        conn.execute(
            """
            GRANT USAGE ON SCHEMA opspilot_knowledge
            TO opspilot_knowledge
            """
        )

        conn.execute(
            """
            GRANT SELECT, INSERT ON
            opspilot_knowledge.chunks
            TO opspilot_knowledge
            """
        )

        conn.execute(
            """
            ALTER ROLE opspilot_knowledge
            SET statement_timeout = '15s'
            """
        )

        # Verify SQL agent isolation.

        reader_access = conn.execute(
            """
            SELECT has_table_privilege(
                'opspilot_reader',
                'opspilot_knowledge.chunks',
                'SELECT'
            )
            """
        ).fetchone()[0]

        if reader_access:
            raise RuntimeError(
                "SQL reader has knowledge access"
            )

        print("PASS: SQL reader isolation")

    # Construct knowledge connection URL.

    parts = urlsplit(admin_url)

    host = parts.netloc.rsplit("@", 1)[-1]

    credentials = (
        f"{ROLE}:{quote(password, safe='')}@{host}"
    )

    knowledge_url = urlunsplit((
        parts.scheme,
        credentials,
        parts.path,
        parts.query,
        parts.fragment
    ))

    # Verify connection.

    with psycopg.connect(
        knowledge_url,
        connect_timeout=10
    ) as conn:

        user = conn.execute(
            "SELECT current_user"
        ).fetchone()[0]

        if user != ROLE:
            raise RuntimeError(
                "Unexpected knowledge database role"
            )

    set_key(
        str(ENV_FILE),
        "KNOWLEDGE_DATABASE_URL",
        knowledge_url
    )

    print("PASS: pgvector enabled")
    print("PASS: Knowledge schema created")
    print("PASS: Restricted knowledge role created")
    print("PASS: Knowledge database connected")
    print("Knowledge configuration completed")


if __name__ == "__main__":

    setup_knowledge()
