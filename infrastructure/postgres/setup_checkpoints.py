
import secrets

from pathlib import Path

import psycopg

from psycopg import sql
from psycopg.conninfo import (
    conninfo_to_dict,
    make_conninfo
)

from dotenv import dotenv_values, set_key


ROOT = Path(__file__).resolve().parents[2]

ENV_FILE = ROOT / ".env"

ROLE = "opspilot_checkpoint"


def setup():

    config = dotenv_values(ENV_FILE)

    if config.get("CHECKPOINT_DATABASE_URL"):
        print("Checkpoint credentials already configured")
        return

    admin_url = config.get("ADMIN_DATABASE_URL")

    if not admin_url:
        raise RuntimeError(
            "ADMIN_DATABASE_URL missing"
        )

    settings = conninfo_to_dict(admin_url)

    host = settings["host"].replace(
        "-pooler.", "."
    )

    admin_direct = make_conninfo(
        admin_url,
        host=host
    )

    password = secrets.token_urlsafe(32)

    with psycopg.connect(
        admin_direct,
        connect_timeout=10
    ) as conn:

        existing = conn.execute(
            """
            SELECT 1 FROM pg_roles
            WHERE rolname = %s
            """,
            (ROLE,)
        ).fetchone()

        if existing:
            raise RuntimeError(
                "Checkpoint role already exists. "
                "Review its existing credentials."
            )

        conn.execute(
            sql.SQL("""
                CREATE ROLE {}
                WITH LOGIN PASSWORD {}
                NOSUPERUSER
                NOCREATEDB
                NOCREATEROLE
                NOREPLICATION
                NOINHERIT
            """).format(
                sql.Identifier(ROLE),
                sql.Literal(password)
            )
        )

        conn.execute("""
            CREATE SCHEMA opspilot_checkpoints
        """)

        conn.execute("""
            REVOKE ALL ON SCHEMA
            opspilot_checkpoints
            FROM PUBLIC,
                 opspilot_reader,
                 opspilot_knowledge
        """)

        conn.execute("""
            GRANT USAGE, CREATE ON SCHEMA
            opspilot_checkpoints
            TO opspilot_checkpoint
        """)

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

        for role in [
            "opspilot_reader",
            "opspilot_knowledge"
        ]:

            allowed = conn.execute(
                """
                SELECT has_schema_privilege(
                    %s,
                    'opspilot_checkpoints',
                    'USAGE'
                )
                """,
                (role,)
            ).fetchone()[0]

            if allowed:
                raise RuntimeError(
                    "Checkpoint isolation failed"
                )

    checkpoint_url = make_conninfo(
        admin_direct,
        user=ROLE,
        password=password
    )

    set_key(
        str(ENV_FILE),
        "CHECKPOINT_DATABASE_URL",
        checkpoint_url
    )

    print("PASS: Checkpoint role created")
    print("PASS: Dedicated schema created")
    print("PASS: Existing role isolation")
    print("Checkpoint credentials configured")


if __name__ == "__main__":

    setup()
