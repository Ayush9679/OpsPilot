
import os
from pathlib import Path
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[3]

load_dotenv(ROOT / ".env")


DATABASE_URL = os.getenv("DATABASE_URL")

EXPECTED_ROLE = os.getenv(
    "SQL_EXPECTED_ROLE",
    "opspilot_reader"
)

CONNECT_TIMEOUT = int(
    os.getenv("SQL_CONNECT_TIMEOUT", "10")
)

STATEMENT_TIMEOUT = int(
    os.getenv("SQL_STATEMENT_TIMEOUT_MS", "10000")
)

MAX_ROWS = int(
    os.getenv("SQL_MAX_ROWS", "100")
)


def get_allowed_schemas():

    raw = os.getenv("SQL_ALLOWED_SCHEMA", "")

    schemas = list(dict.fromkeys(
        schema.strip()
        for schema in raw.split(",")
        if schema.strip()
    ))

    schemas = [
        schema for schema in schemas
        if not schema.startswith("pg_")
        and schema != "information_schema"
    ]

    if not schemas:
        raise RuntimeError(
            "No authorized database schemas configured"
        )

    return schemas


@contextmanager
def get_connection():

    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is not configured"
        )

    if min(
        CONNECT_TIMEOUT,
        STATEMENT_TIMEOUT,
        MAX_ROWS
    ) <= 0:
        raise RuntimeError(
            "Invalid database configuration"
        )

    with psycopg.connect(
        DATABASE_URL,
        connect_timeout=CONNECT_TIMEOUT,
        row_factory=dict_row
    ) as conn:

        conn.read_only = True

        conn.execute(
            "SET LOCAL search_path = pg_catalog"
        )

        conn.execute(
            """
            SELECT set_config(
                'statement_timeout',
                %s,
                true
            )
            """,
            (f"{STATEMENT_TIMEOUT}ms",)
        )

        conn.execute(
            "SET LOCAL lock_timeout = '3s'"
        )

        identity = conn.execute(
            """
            SELECT
                current_user AS role,
                current_setting(
                    'transaction_read_only'
                ) AS read_only
            """
        ).fetchone()

        if identity["role"] != EXPECTED_ROLE:
            raise RuntimeError(
                "Unexpected database role"
            )

        if identity["read_only"] != "on":
            raise RuntimeError(
                "Read-only transaction required"
            )

        yield conn
