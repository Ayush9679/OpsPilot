
import time

import psycopg
from psycopg.rows import tuple_row

from .connection import (
    get_connection,
    MAX_ROWS
)

from .validator import (
    validate_sql,
    SQLValidationError
)


def execute_sql(query, max_rows=None):

    start_time = time.perf_counter()

    try:

        limit = MAX_ROWS if max_rows is None else max_rows

        if (
            type(limit) is not int
            or limit <= 0
            or limit > MAX_ROWS
        ):
            raise SQLValidationError(
                "Invalid result limit"
            )

        # Validate before executing
        validated_query = validate_sql(query)

        with get_connection() as conn:

            # Server-side cursor prevents loading
            # the entire result set into memory

            with conn.cursor(
                name="opspilot_result",
                row_factory=tuple_row
            ) as cursor:

                cursor.execute(validated_query)

                # Fetch one additional row to detect
                # whether the results were truncated

                rows = cursor.fetchmany(limit + 1)

                columns = [
                    column.name
                    for column in (cursor.description or [])
                ]

                truncated = len(rows) > limit

                rows = rows[:limit]

        execution_time = round(
            (time.perf_counter() - start_time) * 1000,
            2
        )

        return {
            "success": True,
            "query": validated_query,
            "columns": columns,
            "rows": [
                list(row) for row in rows
            ],
            "row_count": len(rows),
            "truncated": truncated,
            "execution_time_ms": execution_time,
            "error": None
        }

    except SQLValidationError as error:

        return {
            "success": False,
            "error_type": "validation_error",
            "error": str(error)
        }

    except psycopg.errors.QueryCanceled:

        return {
            "success": False,
            "error_type": "query_timeout",
            "error": "SQL execution timed out"
        }

    except psycopg.errors.InsufficientPrivilege:

        return {
            "success": False,
            "error_type": "permission_denied",
            "error": "Database permission denied"
        }

    except psycopg.Error as error:

        return {
            "success": False,
            "error_type": "database_error",
            "sqlstate": error.sqlstate,
            "error": "Database rejected the query"
        }

    except Exception:

        return {
            "success": False,
            "error_type": "internal_error",
            "error": "SQL execution failed"
        }
