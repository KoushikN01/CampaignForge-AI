
import json
from collections import Counter

from tools.database import fetch_all
from tools.requests import load_requests
from tools.briefs import discover_briefs
from tools.retrieval import get_case_evidence


def load_table(name: str) -> list[dict]:
    allowed_tables = {
        "ads",
        "case_scopes",
        "delivery_report",
        "outcome_reports",
        "secondary_reports",
        "ad_limits",
        "ab_tests",
        "video_segment_metrics",
    }

    if name not in allowed_tables:
        raise ValueError(f"Unknown table: {name}")

    return fetch_all(
        name,
        f'SELECT * FROM "{name}"',
    )


def audit_relationships() -> dict:
    tables = {
        name: load_table(name)
        for name in (
            "ads",
            "case_scopes",
            "delivery_report",
            "outcome_reports",
            "secondary_reports",
            "ad_limits",
            "ab_tests",
            "video_segment_metrics",
        )
    }

    requests = (
        load_requests()
        + load_requests(sample=True)
    )

    case_ids = {
        request.case_id
        for request in requests
    }

    campaign_ids = set(discover_briefs())

    ad_ids = {
        row["ad_id"]
        for row in tables["ads"]
    }

    scope_ids = {
        row["scope_id"]
        for row in tables["case_scopes"]
    }

    delivery_ids = {
        row["delivery_id"]
        for row in tables["delivery_report"]
    }

    issues = []
    checks = Counter()

    def check(
        name: str,
        value,
        valid_values: set,
        record_id: str,
        allow_null: bool = False,
    ):
        checks[name] += 1

        if value is None and allow_null:
            return

        if value not in valid_values:
            issues.append({
                "relationship": name,
                "record_id": record_id,
                "missing_reference": value,
            })

    for row in tables["ads"]:
        check(
            "ads_to_campaigns",
            row["campaign_id"],
            campaign_ids,
            row["ad_id"],
        )

    for row in tables["case_scopes"]:
        check(
            "scopes_to_cases",
            row["case_id"],
            case_ids,
            row["scope_id"],
            allow_null=True,
        )

    for row in tables["delivery_report"]:
        check(
            "deliveries_to_scopes",
            row["scope_id"],
            scope_ids,
            row["delivery_id"],
        )

        check(
            "deliveries_to_ads",
            row["ad_id"],
            ad_ids,
            row["delivery_id"],
        )

    for row in tables["ad_limits"]:
        check(
            "limits_to_scopes",
            row["scope_id"],
            scope_ids,
            row["limit_id"],
        )

        check(
            "limits_to_ads",
            row["ad_id"],
            ad_ids,
            row["limit_id"],
        )

    report_tables = {
        "outcome_reports": "report_id",
        "secondary_reports": "report_id",
        "ab_tests": "comparison_id",
        "video_segment_metrics": "segment_report_id",
    }

    for table, id_column in report_tables.items():
        for row in tables[table]:
            check(
                f"{table}_to_deliveries",
                row["delivery_id"],
                delivery_ids,
                row[id_column],
            )

    return {
        "total_records": sum(
            len(rows)
            for rows in tables.values()
        ),
        "relationship_checks": dict(checks),
        "total_checks": sum(checks.values()),
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_case_evidence(
    case_id: str,
    sample: bool = False,
) -> dict:

    evidence = get_case_evidence(
        case_id,
        sample=sample,
    )

    cutoff = evidence["request"]["as_of"]

    issues = []
    warnings = []

    scope_ids = {
        row["scope_id"]
        for row in evidence["scopes"]
    }

    ad_ids = {
        row["ad_id"]
        for row in evidence["ads"]
    }

    delivery_ids = {
        row["delivery_id"]
        for row in evidence["deliveries"]
    }

    if not scope_ids:
        warnings.append("No case-linked scopes")

    if not delivery_ids:
        warnings.append("No case-linked deliveries")

    for row in evidence["scopes"]:
        if row["case_id"] != case_id:
            issues.append(
                f"Unrelated scope: {row['scope_id']}"
            )

    for row in evidence["deliveries"]:
        if row["delivery_date"] > cutoff:
            issues.append(
                f"Future delivery: {row['delivery_id']}"
            )

        if row["scope_id"] not in scope_ids:
            issues.append(
                f"Missing scope: {row['scope_id']}"
            )

        if row["ad_id"] not in ad_ids:
            issues.append(
                f"Missing advertisement: {row['ad_id']}"
            )

    report_groups = (
        "outcome_reports",
        "secondary_reports",
        "ab_tests",
        "video_segments",
    )

    for group in report_groups:
        for row in evidence[group]:
            if row["reported_on"] > cutoff:
                issues.append(
                    f"Future report in {group}"
                )

            if row["delivery_id"] not in delivery_ids:
                issues.append(
                    f"Unrelated delivery in {group}"
                )

    for row in evidence["ad_limits"]:
        if row["reported_on"] > cutoff:
            issues.append(
                f"Future limit: {row['limit_id']}"
            )

        if row["effective_on"] > cutoff:
            issues.append(
                f"Future-effective limit: {row['limit_id']}"
            )

        if row["scope_id"] not in scope_ids:
            issues.append(
                f"Unrelated limit: {row['limit_id']}"
            )

    return {
        "case_id": case_id,
        "sample": sample,
        "valid": not issues,
        "issues": issues,
        "warnings": warnings,
    }


def audit_all_cases() -> dict:
    results = []
    total = 0

    for sample in (False, True):
        requests = load_requests(sample=sample)

        for request in requests:
            try:
                result = audit_case_evidence(
                    request.case_id,
                    sample=sample,
                )

            except Exception as error:
                result = {
                    "case_id": request.case_id,
                    "sample": sample,
                    "valid": False,
                    "issues": [
                        f"{type(error).__name__}: {error}"
                    ],
                    "warnings": [],
                }

            results.append(result)
            total += 1

            if total % 50 == 0:
                print(f"Audited {total} requests")

    failures = [
        result
        for result in results
        if not result["valid"]
    ]

    warnings = [
        result
        for result in results
        if result["warnings"]
    ]

    return {
        "total_cases": len(results),
        "passed": len(results) - len(failures),
        "failed": len(failures),
        "cases_with_warnings": len(warnings),
        "failures": failures,
        "warnings": warnings,
    }


if __name__ == "__main__":
    from config import CACHE_DIR

    print("DATABASE RELATIONSHIP AUDIT")
    print("=" * 55)

    relationships = audit_relationships()

    print(json.dumps(
        relationships,
        indent=2,
        ensure_ascii=False,
    ))

    print("\nALL-CASE EVIDENCE AUDIT")
    print("=" * 55)

    cases = audit_all_cases()

    print(json.dumps(
        cases,
        indent=2,
        ensure_ascii=False,
    ))

    report = {
        "relationships": relationships,
        "case_evidence": cases,
    }

    CACHE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = CACHE_DIR / "integrity_report.json"

    output_path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"\nReport saved: {output_path}")

    if relationships["issue_count"] or cases["failed"]:
        print("AUDIT COMPLETED WITH ISSUES")
        raise SystemExit(1)

    print("INTEGRITY AUDIT PASSED")
