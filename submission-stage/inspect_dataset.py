import csv
import json
import sqlite3
from pathlib import Path
from collections import Counter


ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT_DIR / "dataset"


def section(title):
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def quote_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def inspect_database(db_path):
    section(f"DATABASE: {db_path.name}")

    connection = sqlite3.connect(
        db_path.resolve().as_uri() + "?mode=ro",
        uri=True
    )

    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA query_only = ON")

        tables = connection.execute(
            """
            SELECT name, sql
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        print(f"Total tables: {len(tables)}")

        for table in tables:
            table_name = table["name"]
            safe_name = quote_identifier(table_name)

            print(f"\nTABLE: {table_name}")
            print("-" * 60)

            row_count = connection.execute(
                f"SELECT COUNT(*) FROM {safe_name}"
            ).fetchone()[0]

            print(f"Total records: {row_count}")

            columns = connection.execute(
                f"PRAGMA table_info({safe_name})"
            ).fetchall()

            print("\nColumns:")

            for column in columns:
                print(
                    f"  {column['name']:<30} "
                    f"{column['type']:<15} "
                    f"PK={column['pk']} "
                    f"NOT_NULL={column['notnull']}"
                )

            print("\nTable definition:")
            print(table["sql"])

            foreign_keys = connection.execute(
                f"PRAGMA foreign_key_list({safe_name})"
            ).fetchall()

            print("\nForeign keys:")

            if foreign_keys:
                for key in foreign_keys:
                    print(dict(key))
            else:
                print("  No declared foreign keys.")

            indexes = connection.execute(
                f"PRAGMA index_list({safe_name})"
            ).fetchall()

            print("\nIndexes:")

            for index in indexes:
                print(dict(index))

            samples = connection.execute(
                f"SELECT * FROM {safe_name} LIMIT 2"
            ).fetchall()

            print("\nSample records:")

            for sample in samples:
                print(
                    json.dumps(
                        dict(sample),
                        indent=2,
                        ensure_ascii=False,
                        default=str
                    )
                )

    finally:
        connection.close()


def inspect_requests(filename):
    section(f"REQUEST ANALYSIS: {filename}")

    path = DATASET_DIR / filename

    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)
        rows = list(reader)

        print(f"Total requests: {len(rows)}")
        print(f"Columns: {reader.fieldnames}")

    campaign_counts = Counter(
        row.get("campaign_id") for row in rows
    )

    objective_counts = Counter(
        row.get("objective") for row in rows
    )

    success_events = Counter(
        row.get("success_event") for row in rows
    )

    secondary_metrics = Counter(
        row.get("secondary_metric") for row in rows
    )

    case_ids = [
        row.get("case_id") for row in rows
    ]

    print(f"\nUnique campaigns: {len(campaign_counts)}")
    print(f"Unique case IDs: {len(set(case_ids))}")
    print(f"Duplicate case IDs: {len(case_ids) - len(set(case_ids))}")

    print("\nObjectives:")
    for name, count in objective_counts.items():
        print(f"  {name}: {count}")

    print("\nSuccess events:")
    for name, count in success_events.items():
        print(f"  {name}: {count}")

    print("\nSecondary metrics:")
    for name, count in secondary_metrics.items():
        print(f"  {name}: {count}")

    print("\nRequests per campaign:")
    for name, count in sorted(campaign_counts.items()):
        print(f"  {name}: {count}")

    print("\nFirst two requests:")
    for row in rows[:2]:
        print(json.dumps(row, indent=2, ensure_ascii=False))


def inspect_sample_outputs():
    section("WORKED SAMPLE OUTPUTS")

    path = DATASET_DIR / "sample_output.csv"

    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)
        rows = list(reader)

        print(f"Total worked outputs: {len(rows)}")
        print(f"Output columns: {reader.fieldnames}")

    if not rows:
        return

    print("\nFirst worked output:")

    for key, value in rows[0].items():
        print(f"\n{key}:")

        if key.endswith("_json"):
            try:
                parsed = json.loads(value)
                print(
                    json.dumps(
                        parsed,
                        indent=2,
                        ensure_ascii=False
                    )
                )
            except (json.JSONDecodeError, TypeError):
                print(value)
        else:
            print(value)


def inspect_assets():
    section("CAMPAIGN BRIEFS AND MEDIA")

    briefs_dir = DATASET_DIR / "campaign_briefs"
    media_dir = DATASET_DIR / "media"

    briefs = [
        path for path in briefs_dir.rglob("*")
        if path.is_file()
    ]

    media = [
        path for path in media_dir.rglob("*")
        if path.is_file()
    ]

    print(f"Campaign brief files: {len(briefs)}")
    print(f"Media files: {len(media)}")

    print("\nCampaign brief formats:")
    for extension, count in Counter(
        path.suffix.lower() for path in briefs
    ).items():
        print(f"  {extension}: {count}")

    print("\nMedia formats:")
    for extension, count in Counter(
        path.suffix.lower() for path in media
    ).items():
        print(f"  {extension}: {count}")

    print("\nSample brief paths:")
    for path in sorted(briefs)[:5]:
        print(path.relative_to(DATASET_DIR))

    print("\nSample media paths:")
    for path in sorted(media)[:5]:
        print(path.relative_to(DATASET_DIR))


def main():
    section("CAMPAIGNFORGE AI - DATASET INSPECTION")

    print(f"Repository: {ROOT_DIR}")
    print(f"Dataset: {DATASET_DIR}")
    print("Database access: READ ONLY")

    if not DATASET_DIR.is_dir():
        raise FileNotFoundError(
            f"Dataset directory not found: {DATASET_DIR}"
        )

    databases = sorted(DATASET_DIR.glob("*.sqlite"))

    print(f"SQLite databases found: {len(databases)}")

    for database in databases:
        inspect_database(database)

    inspect_requests("marketing_requests.csv")
    inspect_requests("sample_marketing_requests.csv")
    inspect_sample_outputs()
    inspect_assets()

    section("INSPECTION COMPLETED")
    print("Dataset inspection finished successfully.")


if __name__ == "__main__":
    main()
