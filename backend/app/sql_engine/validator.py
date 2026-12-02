
import sqlglot

from sqlglot import exp
from sqlglot.errors import ErrorLevel, SqlglotError
from sqlglot.optimizer.scope import Scope, traverse_scope

from .introspection import discover_schema


class SQLValidationError(ValueError):
    pass


# SQL syntax allowlist.
# These are SQL operations, NOT business tables.

ALLOWED_NODES = {
    "select", "from", "table", "identifier",
    "column", "star", "alias", "tablealias",
    "join", "where", "group", "having",
    "order", "ordered", "limit", "offset",
    "literal", "null", "boolean", "distinct",

    # Comparison and logical operations
    "and", "or", "not", "eq", "neq",
    "gt", "gte", "lt", "lte", "is",
    "in", "between", "like", "ilike",

    # Mathematical operations
    "add", "sub", "mul", "div",
    "mod", "neg", "paren",

    # Approved aggregate and scalar functions
    "count", "sum", "avg", "min", "max",
    "round", "abs", "lower", "upper",
    "length", "coalesce", "nullif",
    "case", "if",

    # Subqueries and common table expressions
    "subquery", "exists", "with", "cte",
    "union", "intersect", "except",

    # Window functions
    "window", "windowspec",
    "rownumber", "rank", "denserank",

    # Date expressions
    "currentdate", "datetrunc",
    "timestamptrunc", "extract", "var"
}


MAX_SQL_LENGTH = 20000


def validate_sql(query, metadata=None):

    if not isinstance(query, str):
        raise SQLValidationError(
            "SQL query must be a string"
        )

    if not query.strip():
        raise SQLValidationError(
            "SQL query cannot be empty"
        )

    if len(query) > MAX_SQL_LENGTH:
        raise SQLValidationError(
            "SQL query exceeds maximum length"
        )

    # Parse the SQL statement into an AST
    try:

        statements = sqlglot.parse(
            query,
            read="postgres",
            error_level=ErrorLevel.RAISE
        )

    except SqlglotError:

        raise SQLValidationError(
            "Invalid SQL syntax"
        ) from None

    if len(statements) != 1:
        raise SQLValidationError(
            "Exactly one SQL statement is allowed"
        )

    tree = statements[0]

    # Only analytical queries are permitted
    if not isinstance(
        tree,
        (
            exp.Select,
            exp.Union,
            exp.Intersect,
            exp.Except
        )
    ):
        raise SQLValidationError(
            "Only read-only SELECT queries are allowed"
        )

    # Fail closed for unsupported SQL operations
    for node in tree.walk():

        if node.key not in ALLOWED_NODES:
            raise SQLValidationError(
                f"Unsupported SQL operation: {node.key}"
            )

        if isinstance(node, exp.With):
            if node.args.get("recursive"):
                raise SQLValidationError(
                    "Recursive CTEs are not allowed"
                )

        if isinstance(node, exp.Identifier):

            if (
                not node.args.get("quoted")
                and node.name != node.name.lower()
            ):
                raise SQLValidationError(
                    "Use lowercase unquoted identifiers"
                )

    # Discover authorized tables dynamically
    if metadata is None:
        metadata = discover_schema()

    authorized_tables = {
        (table["schema"], table["table"])
        for table in metadata["tables"]
    }

    checked_tables = set()

    # Resolve physical tables separately from CTEs
    try:

        scopes = traverse_scope(tree)

        for scope in scopes:

            for _, (node, source) in (
                scope.selected_sources.items()
            ):

                if not isinstance(node, exp.Table):
                    continue

                checked_tables.add(id(node))

                if not isinstance(
                    node.this, exp.Identifier
                ):
                    raise SQLValidationError(
                        "Table functions are not allowed"
                    )

                # Reject special table modifiers
                for key, value in node.args.items():

                    if (
                        key not in {
                            "this", "db", "catalog", "alias"
                        }
                        and value
                    ):
                        raise SQLValidationError(
                            "Unsupported table modifier"
                        )

                if node.catalog:
                    raise SQLValidationError(
                        "Cross-database access is not allowed"
                    )

                # CTE references are not physical tables
                if isinstance(source, Scope):

                    if node.db:
                        raise SQLValidationError(
                            "Invalid CTE reference"
                        )

                    continue

                if not isinstance(source, exp.Table):
                    raise SQLValidationError(
                        "Unsupported data source"
                    )

                # Require explicit schema qualification
                if not node.db:
                    raise SQLValidationError(
                        "Use schema-qualified table names"
                    )

                table_reference = (
                    node.db,
                    node.name
                )

                if table_reference not in authorized_tables:
                    raise SQLValidationError(
                        "Unauthorized or nonexistent table"
                    )

        # Ensure every table reference was inspected
        for table in tree.find_all(exp.Table):

            if id(table) not in checked_tables:
                raise SQLValidationError(
                    "Unresolved table reference"
                )

        # Generate normalized PostgreSQL SQL
        return tree.sql(
            dialect="postgres",
            unsupported_level=ErrorLevel.RAISE,
            comments=False
        )

    except SqlglotError:

        raise SQLValidationError(
            "Unable to validate SQL structure"
        ) from None
