
import json
from collections import Counter, defaultdict

from config import CACHE_DIR
from tools.database import fetch_all
from tools.requests import load_requests


def inspect_advanced_relationships() -> dict:
    ads = fetch_all(
        "ads",
        "SELECT * FROM ads",
    )

    scopes = fetch_all(
        "case_scopes",
        "SELECT * FROM case_scopes",
    )

    deliveries = fetch_all(
        "delivery_report",
        "SELECT * FROM delivery_report",
    )

    comparisons = fetch_all(
        "ab_tests",
        "SELECT * FROM ab_tests",
    )

    outcomes = fetch_all(
        "outcome_reports",
        "SELECT * FROM outcome_reports",
    )

    secondary = fetch_all(
        "secondary_reports",
        "SELECT * FROM secondary_reports",
    )

    limits = fetch_all(
        "ad_limits",
        "SELECT * FROM ad_limits",
    )

    segments = fetch_all(
        "video_segment_metrics",
        "SELECT * FROM video_segment_metrics",
    )

    requests = (
        load_requests()
        + load_requests(sample=True)
    )

    ads_by_id = {
        row["ad_id"]: row
        for row in ads
    }

    scopes_by_id = {
        row["scope_id"]: row
        for row in scopes
    }

    deliveries_by_id = {
        row["delivery_id"]: row
        for row in deliveries
    }

    requests_by_id = {
        request.case_id: request
        for request in requests
    }

    peer_ads = [
        row for row in ads
        if row["ad_source"] == "peer"
    ]

    unlinked_scopes = [
        row for row in scopes
        if row["case_id"] is None
    ]

    peer_deliveries = [
        row for row in deliveries
        if ads_by_id[row["ad_id"]]["ad_source"] == "peer"
    ]

    unlinked_deliveries = [
        row for row in deliveries
        if scopes_by_id[row["scope_id"]]["case_id"] is None
    ]

    comparison_groups = defaultdict(list)

    for row in comparisons:
        comparison_groups[
            row["comparison_id"]
        ].append(row)

    cross_scope_comparisons = []
    cross_case_comparisons = []
    incomplete_comparisons = []

    for comparison_id, rows in comparison_groups.items():

        scope_ids = {
            deliveries_by_id[
                row["delivery_id"]
            ]["scope_id"]
            for row in rows
        }

        case_ids = {
            scopes_by_id[scope_id]["case_id"]
            for scope_id in scope_ids
        }

        arm_ids = {
            row["arm_id"]
            for row in rows
        }

        details = {
            "comparison_id": comparison_id,
            "scope_ids": sorted(scope_ids),
            "case_ids": sorted(
                case_ids,
                key=lambda value: value or "",
            ),
            "arm_ids": sorted(arm_ids),
            "delivery_ids": sorted({
                row["delivery_id"]
                for row in rows
            }),
        }

        if len(scope_ids) > 1:
            cross_scope_comparisons.append(details)

        if len(case_ids) > 1:
            cross_case_comparisons.append(details)

        if len(arm_ids) < 2:
            incomplete_comparisons.append(details)

    outcome_groups = defaultdict(list)

    for row in outcomes:
        key = (
            row["delivery_id"],
            row["event"],
        )

        outcome_groups[key].append(row)

    secondary_groups = defaultdict(list)

    for row in secondary:
        key = (
            row["delivery_id"],
            row["metric"],
        )

        secondary_groups[key].append(row)

    limit_groups = defaultdict(list)

    for row in limits:
        key = (
            row["scope_id"],
            row["ad_id"],
        )

        limit_groups[key].append(row)

    segment_groups = defaultdict(list)

    for row in segments:
        key = (
            row["delivery_id"],
            row["segment_start_ms"],
            row["segment_end_ms"],
        )

        segment_groups[key].append(row)

    outcome_revisions = [
        rows
        for rows in outcome_groups.values()
        if len(rows) > 1
    ]

    secondary_revisions = [
        rows
        for rows in secondary_groups.values()
        if len(rows) > 1
    ]

    repeated_limits = [
        rows
        for rows in limit_groups.values()
        if len(rows) > 1
    ]

    repeated_segments = [
        rows
        for rows in segment_groups.values()
        if len(rows) > 1
    ]

    future_effective_limits = []

    for row in limits:
        scope = scopes_by_id[row["scope_id"]]

        request = requests_by_id.get(
            scope["case_id"]
        )

        if request is None:
            continue

        if (
            row["reported_on"] <= request.as_of
            and row["effective_on"] > request.as_of
        ):
            future_effective_limits.append({
                "case_id": request.case_id,
                "as_of": request.as_of,
                "decision_deadline": request.decision_deadline,
                "limit": row,
            })

    report = {
        "advertisements": {
            "source_distribution": dict(Counter(
                row["ad_source"]
                for row in ads
            )),
            "peer_ads": len(peer_ads),
            "peer_deliveries": len(peer_deliveries),
            "peer_ad_examples": peer_ads[:5],
        },

        "scopes": {
            "unlinked_scopes": len(unlinked_scopes),
            "unlinked_deliveries": len(unlinked_deliveries),
            "examples": unlinked_scopes[:5],
        },

        "comparisons": {
            "total_comparisons": len(comparison_groups),
            "cross_scope_count": len(
                cross_scope_comparisons
            ),
            "cross_case_count": len(
                cross_case_comparisons
            ),
            "single_arm_count": len(
                incomplete_comparisons
            ),
            "cross_scope_examples":
                cross_scope_comparisons[:5],
            "cross_case_examples":
                cross_case_comparisons[:5],
        },

        "report_revisions": {
            "outcome_revision_groups": len(
                outcome_revisions
            ),
            "secondary_revision_groups": len(
                secondary_revisions
            ),
            "repeated_limit_groups": len(
                repeated_limits
            ),
            "repeated_segment_groups": len(
                repeated_segments
            ),
            "outcome_examples":
                outcome_revisions[:3],
            "secondary_examples":
                secondary_revisions[:3],
            "limit_examples":
                repeated_limits[:3],
            "segment_examples":
                repeated_segments[:3],
        },

        "future_effective_limits": {
            "count": len(future_effective_limits),
            "examples": future_effective_limits[:5],
        },

        "missing_values": {
            "null_outcome_counts": sum(
                row["count"] is None
                for row in outcomes
            ),
            "confirmed_zero_outcomes": sum(
                row["count"] == 0
                for row in outcomes
            ),
            "null_secondary_numerators": sum(
                row["numerator"] is None
                for row in secondary
            ),
            "zero_secondary_denominators": sum(
                row["denominator"] == 0
                for row in secondary
            ),
        },
    }

    return report


if __name__ == "__main__":
    report = inspect_advanced_relationships()

    content = json.dumps(
        report,
        indent=2,
        ensure_ascii=False,
    )

    print("ADVANCED DATASET INSPECTION")
    print("=" * 55)
    print(content)

    CACHE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        CACHE_DIR / "advanced_inspection.json"
    )

    output_path.write_text(
        content,
        encoding="utf-8",
    )

    print(f"\nReport saved: {output_path}")
    print("Advanced inspection completed successfully")
