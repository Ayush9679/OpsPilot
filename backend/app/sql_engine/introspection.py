
import json

from .connection import (
    get_connection,
    get_allowed_schemas
)


def discover_schema():

    allowed_schemas = get_allowed_schemas()

    with get_connection() as conn:

        # Discover authorized database tables

        tables = conn.execute(
            """
            SELECT
                c.oid AS table_oid,
                n.nspname AS schema_name,
                c.relname AS table_name

            FROM pg_catalog.pg_class c

            JOIN pg_catalog.pg_namespace n
                ON n.oid = c.relnamespace

            WHERE n.nspname = ANY(%s::text[])

              AND c.relkind IN ('r', 'p')

              AND has_schema_privilege(
                  n.oid, 'USAGE'
              )

              AND has_table_privilege(
                  c.oid, 'SELECT'
              )

            ORDER BY
                n.nspname,
                c.relname
            """,
            (allowed_schemas,)
        ).fetchall()

        metadata = {
            "database": conn.execute(
                "SELECT current_database() AS name"
            ).fetchone()["name"],

            "allowed_schemas": allowed_schemas,

            "tables": []
        }

        if not tables:
            return metadata

        table_oids = [
            table["table_oid"]
            for table in tables
        ]

        # Discover columns and data types

        columns = conn.execute(
            """
            SELECT
                a.attrelid AS table_oid,
                a.attname AS column_name,

                pg_catalog.format_type(
                    a.atttypid,
                    a.atttypmod
                ) AS data_type,

                NOT a.attnotnull AS nullable

            FROM pg_catalog.pg_attribute a

            WHERE a.attrelid = ANY(%s::oid[])

              AND a.attnum > 0

              AND NOT a.attisdropped

            ORDER BY
                a.attrelid,
                a.attnum
            """,
            (table_oids,)
        ).fetchall()

        # Discover primary and foreign keys

        constraints = conn.execute(
            """
            SELECT
                con.conrelid AS table_oid,
                con.conname AS constraint_name,
                con.contype AS constraint_type,
                con.confrelid AS referenced_oid,

                ARRAY(
                    SELECT a.attname

                    FROM unnest(con.conkey)
                    WITH ORDINALITY AS k(attnum, pos)

                    JOIN pg_catalog.pg_attribute a
                      ON a.attrelid = con.conrelid
                     AND a.attnum = k.attnum

                    ORDER BY k.pos
                ) AS columns,

                ARRAY(
                    SELECT a.attname

                    FROM unnest(con.confkey)
                    WITH ORDINALITY AS k(attnum, pos)

                    JOIN pg_catalog.pg_attribute a
                      ON a.attrelid = con.confrelid
                     AND a.attnum = k.attnum

                    ORDER BY k.pos
                ) AS referenced_columns

            FROM pg_catalog.pg_constraint con

            WHERE con.conrelid = ANY(%s::oid[])

              AND (
                  con.contype = 'p'

                  OR (
                      con.contype = 'f'

                      AND con.confrelid =
                          ANY(%s::oid[])
                  )
              )

            ORDER BY con.conname
            """,
            (table_oids, table_oids)
        ).fetchall()

    # Build a structured metadata representation

    table_map = {}

    for table in tables:

        table_map[table["table_oid"]] = {
            "schema": table["schema_name"],
            "table": table["table_name"],
            "columns": [],
            "primary_key": [],
            "foreign_keys": []
        }

    for column in columns:

        table_map[column["table_oid"]][
            "columns"
        ].append({
            "name": column["column_name"],
            "data_type": column["data_type"],
            "nullable": column["nullable"]
        })

    for constraint in constraints:

        table = table_map[
            constraint["table_oid"]
        ]

        if constraint["constraint_type"] == "p":

            table["primary_key"] = (
                constraint["columns"]
            )

        elif constraint["constraint_type"] == "f":

            referenced = table_map[
                constraint["referenced_oid"]
            ]

            table["foreign_keys"].append({
                "name": constraint["constraint_name"],
                "columns": constraint["columns"],
                "referenced_schema": referenced["schema"],
                "referenced_table": referenced["table"],
                "referenced_columns":
                    constraint["referenced_columns"]
            })

    metadata["tables"] = list(
        table_map.values()
    )

    return metadata


def get_schema_context():

    return json.dumps(
        discover_schema(),
        indent=2,
        ensure_ascii=False
    )


if __name__ == "__main__":

    print(get_schema_context())
