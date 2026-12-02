
from pathlib import Path

import psycopg
from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[2]

config = dotenv_values(ROOT / ".env")

DATABASE_URL = config["DATABASE_URL"]
SCHEMA = config["SQL_ALLOWED_SCHEMA"]


with psycopg.connect(DATABASE_URL) as conn:

    print("Current user:", conn.execute(
        "SELECT current_user"
    ).fetchone()[0])

    print("Read-only mode:", conn.execute(
        "SHOW transaction_read_only"
    ).fetchone()[0])

    print("Statement timeout:", conn.execute(
        "SHOW statement_timeout"
    ).fetchone()[0])

    elevated = conn.execute(
        """
        SELECT pg_has_role(
            current_user, 'neon_superuser', 'MEMBER'
        )
        """
    ).fetchone()[0]

    print("Elevated Neon privileges:", elevated)

    if elevated:
        raise RuntimeError("Reader has elevated privileges")

    tables = conn.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = %s
          AND table_type = 'BASE TABLE'
        """,
        (SCHEMA,)
    ).fetchall()

    if not tables:
        raise RuntimeError("No accessible tables found")

    for (table,) in tables:

        print(f"\nTable: {table}")

        for permission in [
            "SELECT",
            "INSERT",
            "UPDATE",
            "DELETE",
            "TRUNCATE"
        ]:

            allowed = conn.execute(
                """
                SELECT has_table_privilege(
                    current_user,
                    format('%%I.%%I', %s::text, %s::text),
                    %s
                )
                """,
                (SCHEMA, table, permission)
            ).fetchone()[0]

            print(
                f"{permission}:",
                "ALLOWED" if allowed else "DENIED"
            )

            if allowed != (permission == "SELECT"):
                raise RuntimeError(
                    f"Unexpected {permission} permission"
                )

    can_create = conn.execute(
        """
        SELECT has_schema_privilege(
            current_user, %s, 'CREATE'
        )
        """,
        (SCHEMA,)
    ).fetchone()[0]

    if can_create:
        raise RuntimeError("Unexpected schema CREATE permission")

    print("\nDatabase permission checks passed")
