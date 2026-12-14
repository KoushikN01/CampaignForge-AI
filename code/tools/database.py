
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Iterator

from config import DATABASE_NAMES, get_database_path


@lru_cache(maxsize=8)
def resolve_database(name: str):
    return get_database_path(name).resolve()


@contextmanager
def connect_database(name: str) -> Iterator[sqlite3.Connection]:

    path = resolve_database(name)
    uri = path.as_uri() + "?mode=ro"

    connection = sqlite3.connect(
        uri,
        uri=True,
        timeout=10,
    )

    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA query_only = ON")
        yield connection

    finally:
        connection.close()


def fetch_all(
    database: str,
    query: str,
    params: tuple = (),
) -> list[dict[str, Any]]:

    query = query.strip()

    if not query:
        raise ValueError("SQL query cannot be empty")

    first_keyword = query.split(maxsplit=1)[0].upper()

    if first_keyword != "SELECT":
        raise ValueError("Only SELECT queries are allowed")

    with connect_database(database) as connection:

        cursor = connection.execute(query, params)

        return [
            dict(row)
            for row in cursor.fetchall()
        ]


def fetch_one(
    database: str,
    query: str,
    params: tuple = (),
) -> dict[str, Any] | None:

    rows = fetch_all(
        database,
        query,
        params,
    )

    return rows[0] if rows else None


def get_tables(database: str) -> list[str]:

    rows = fetch_all(
        database,
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name
        """,
    )

    return [
        row["name"]
        for row in rows
    ]


def get_row_count(database: str, table: str) -> int:

    if table not in get_tables(database):
        raise ValueError(f"Unknown table: {table}")

    safe_table = table.replace('"', '""')

    result = fetch_one(
        database,
        f'SELECT COUNT(*) AS total FROM "{safe_table}"',
    )

    return result["total"]


def check_database_health() -> dict[str, Any]:

    report = {}

    for database in DATABASE_NAMES:

        tables = get_tables(database)

        report[database] = {
            "status": "ok",
            "tables": {
                table: get_row_count(database, table)
                for table in tables
            },
        }

    return report


if __name__ == "__main__":

    report = check_database_health()

    total_records = 0

    print("DATABASE HEALTH CHECK")
    print("=" * 55)

    for database, details in report.items():

        print(f"\n[OK] {database}")

        for table, count in details["tables"].items():

            print(f"  Table: {table}")
            print(f"  Records: {count}")

            total_records += count

    print("\n" + "=" * 55)
    print(f"Databases verified: {len(report)}")
    print(f"Total records: {total_records}")
    print("Database health check completed successfully")
