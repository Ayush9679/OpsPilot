
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, quote

import psycopg
from psycopg import sql
from dotenv import dotenv_values, set_key


ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"

config = dotenv_values(ENV_FILE)

ADMIN_URL = config.get("ADMIN_DATABASE_URL")
READER_PASSWORD = config.get("OPSPILOT_READER_PASSWORD")

READER_ROLE = "opspilot_reader"

# Configurable schema authorization
ALLOWED_SCHEMA = config.get("SQL_ALLOWED_SCHEMA", "business")


def setup_reader():

    if not ADMIN_URL or not READER_PASSWORD:
        raise RuntimeError("Database credentials are missing")

    if len(READER_PASSWORD) < 16:
        raise RuntimeError("Reader password is too short")

    if READER_PASSWORD.startswith("replace_with"):
        raise RuntimeError("Replace the password placeholder")

    role = sql.Identifier(READER_ROLE)
    schema = sql.Identifier(ALLOWED_SCHEMA)

    with psycopg.connect(
        ADMIN_URL,
        connect_timeout=10
    ) as conn:

        # Ensure this is a new, restricted role
        existing = conn.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s",
            (READER_ROLE,)
        ).fetchone()

        if existing:
            raise RuntimeError(
                "Reader role already exists. Review its permissions."
            )

        conn.execute(
            sql.SQL(
                """
                CREATE ROLE {}
                WITH LOGIN
                PASSWORD {}
                NOSUPERUSER
                NOCREATEDB
                NOCREATEROLE
                NOREPLICATION
                """
            ).format(
                role,
                sql.Literal(READER_PASSWORD)
            )
        )

        database = conn.execute(
            "SELECT current_database()"
        ).fetchone()[0]

        # Allow database connection
        conn.execute(
            sql.SQL(
                "GRANT CONNECT ON DATABASE {} TO {}"
            ).format(sql.Identifier(database), role)
        )

        # Allow access to the authorized schema
        conn.execute(
            sql.SQL(
                "GRANT USAGE ON SCHEMA {} TO {}"
            ).format(schema, role)
        )

        # Allow reading existing tables
        conn.execute(
            sql.SQL(
                "GRANT SELECT ON ALL TABLES "
                "IN SCHEMA {} TO {}"
            ).format(schema, role)
        )

        # Allow reading future tables created by this owner
        conn.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES "
                "IN SCHEMA {} "
                "GRANT SELECT ON TABLES TO {}"
            ).format(schema, role)
        )

        # Enable read-only transactions by default
        conn.execute(
            sql.SQL(
                "ALTER ROLE {} "
                "SET default_transaction_read_only = on"
            ).format(role)
        )

        # Limit expensive queries
        conn.execute(
            sql.SQL(
                "ALTER ROLE {} SET statement_timeout = '10s'"
            ).format(role)
        )

        conn.execute(
            sql.SQL(
                "ALTER ROLE {} SET lock_timeout = '3s'"
            ).format(role)
        )

    # Construct the reader connection URL
    parts = urlsplit(ADMIN_URL)

    host = parts.netloc.rsplit("@", 1)[-1]

    credentials = (
        f"{READER_ROLE}:"
        f"{quote(READER_PASSWORD, safe='')}@{host}"
    )

    reader_url = urlunsplit(
        (
            parts.scheme,
            credentials,
            parts.path,
            parts.query,
            parts.fragment
        )
    )

    # Verify reader connectivity before saving
    with psycopg.connect(
        reader_url,
        connect_timeout=10
    ) as conn:

        user = conn.execute(
            "SELECT current_user"
        ).fetchone()[0]

        if user != READER_ROLE:
            raise RuntimeError("Unexpected database role")

    set_key(str(ENV_FILE), "DATABASE_URL", reader_url)
    set_key(str(ENV_FILE), "SQL_ALLOWED_SCHEMA", ALLOWED_SCHEMA)

    print("Reader role created successfully")
    print("Database connection verified")
    print("Read-only defaults configured")
    print("DATABASE_URL configured in .env")


if __name__ == "__main__":
    setup_reader()
