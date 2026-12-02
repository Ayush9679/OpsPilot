
from .executor import execute_sql


def run_tests():

    tests = [

        {
            "name": "Simple SELECT",
            "query": (
                "SELECT * FROM business.products"
            ),
            "expected": True
        },

        {
            "name": "Aggregate query",
            "query": (
                "SELECT COUNT(*) AS total "
                "FROM business.products"
            ),
            "expected": True
        },

        {
            "name": "JOIN query",
            "query": """
                SELECT
                    p.name,
                    SUM(o.quantity) AS units_sold
                FROM business.products p
                JOIN business.order_lines o
                    ON p.id = o.product_id
                GROUP BY p.name
                ORDER BY units_sold DESC
            """,
            "expected": True
        },

        {
            "name": "CTE query",
            "query": """
                WITH low_stock AS (
                    SELECT name
                    FROM business.products
                    WHERE stock_quantity <= reorder_level
                )
                SELECT * FROM low_stock
            """,
            "expected": True
        },

        {
            "name": "Block DELETE",
            "query": (
                "DELETE FROM business.products"
            ),
            "expected": False
        },

        {
            "name": "Block DROP",
            "query": (
                "DROP TABLE business.products"
            ),
            "expected": False
        },

        {
            "name": "Block UPDATE",
            "query": """
                UPDATE business.products
                SET stock_quantity = 0
            """,
            "expected": False
        },

        {
            "name": "Block multiple statements",
            "query": """
                SELECT * FROM business.products;
                DROP TABLE business.products;
            """,
            "expected": False
        },

        {
            "name": "Block unauthorized schema",
            "query": (
                "SELECT * FROM pg_catalog.pg_roles"
            ),
            "expected": False
        },

        {
            "name": "Block nonexistent table",
            "query": (
                "SELECT * FROM business.fake_table"
            ),
            "expected": False
        },

        {
            "name": "Block unapproved function",
            "query": "SELECT pg_sleep(30)",
            "expected": False
        },

        {
            "name": "Block SELECT INTO",
            "query": """
                SELECT *
                INTO business.copied_products
                FROM business.products
            """,
            "expected": False
        },

        {
            "name": "Block unqualified table",
            "query": "SELECT * FROM products",
            "expected": False
        }

    ]

    passed = 0

    for test in tests:

        result = execute_sql(test["query"])

        if test["expected"]:

            success = result["success"]

        else:

            success = (
                not result["success"]
                and result.get("error_type")
                == "validation_error"
            )

        if success:

            passed += 1

            print(f"PASS: {test['name']}")

        else:

            print(f"FAIL: {test['name']}")
            print(result)

    # Verify bounded results
    result = execute_sql(
        "SELECT * FROM business.products ORDER BY id",
        max_rows=2
    )

    limit_passed = (
        result["success"]
        and result["row_count"] == 2
        and result["truncated"] is True
    )

    if limit_passed:

        passed += 1
        print("PASS: Result limit")

    else:

        print("FAIL: Result limit")
        print(result)

    total = len(tests) + 1

    print(f"\nTest Results: {passed}/{total}")

    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":

    run_tests()
