
from collections import defaultdict
from typing import Any

from tools.database import fetch_all
from tools.retrieval import (
    get_case_evidence,
    get_outcome_reports,
    get_secondary_reports,
    get_video_segments,
)


def latest_reports(
    rows: list[dict],
    key_fields: tuple[str, ...],
    as_of: str,
) -> list[dict]:

    latest = {}

    for row in rows:
        if row["reported_on"] > as_of:
            continue

        key = tuple(
            row[field]
            for field in key_fields
        )

        previous = latest.get(key)

        if (
            previous is None
            or row["reported_on"] > previous["reported_on"]
        ):
            latest[key] = dict(row)

    return list(latest.values())


def resolve_outcomes(
    rows: list[dict],
    as_of: str,
) -> list[dict]:

    return latest_reports(
        rows,
        ("delivery_id", "event"),
        as_of,
    )


def resolve_secondary(
    rows: list[dict],
    as_of: str,
) -> list[dict]:

    return latest_reports(
        rows,
        ("delivery_id", "metric", "window_days"),
        as_of,
    )


def get_outcome_status(
    report: dict | None,
) -> str:

    if report is None:
        return "unavailable"

    if report["count"] is not None:
        return "confirmed"

    if report.get("settles_on"):
        return "pending"

    return "unavailable"


def get_secondary_status(
    report: dict | None,
) -> str:

    if report is None:
        return "unavailable"

    if report["numerator"] is None:
        if report.get("settles_on"):
            return "pending"

        return "unavailable"

    denominator = report.get("denominator")

    if denominator is None or denominator <= 0:
        return "unavailable"

    return "confirmed"


def get_known_limits(
    scope_ids: list[str],
    as_of: str,
) -> list[dict]:

    if not scope_ids:
        return []

    placeholders = ",".join(
        "?" for _ in scope_ids
    )

    return fetch_all(
        "ad_limits",
        f"""
        SELECT *
        FROM ad_limits
        WHERE scope_id IN ({placeholders})
          AND reported_on <= ?
        ORDER BY effective_on, reported_on, limit_id
        """,
        (*scope_ids, as_of),
    )


def resolve_limits(
    rows: list[dict],
    as_of: str,
    effective_date: str | None = None,
) -> list[dict]:

    effective_date = effective_date or as_of

    latest = {}

    for row in rows:
        if row["reported_on"] > as_of:
            continue

        if row["effective_on"] > effective_date:
            continue

        key = (
            row["scope_id"],
            row["ad_id"],
        )

        previous = latest.get(key)

        current_order = (
            row["effective_on"],
            row["reported_on"],
        )

        if previous is None:
            latest[key] = row
            continue

        previous_order = (
            previous["effective_on"],
            previous["reported_on"],
        )

        if current_order > previous_order:
            latest[key] = row

    return list(latest.values())


def get_peer_evidence(
    campaign_id: str,
    as_of: str,
) -> dict:

    ads = fetch_all(
        "ads",
        """
        SELECT *
        FROM ads
        WHERE campaign_id = ?
          AND ad_source = 'peer'
        ORDER BY ad_id
        """,
        (campaign_id,),
    )

    ad_ids = [
        row["ad_id"]
        for row in ads
    ]

    if not ad_ids:
        return {
            "ads": [],
            "scopes": [],
            "deliveries": [],
            "outcome_reports": [],
            "secondary_reports": [],
            "video_segments": [],
        }

    placeholders = ",".join(
        "?" for _ in ad_ids
    )

    deliveries = fetch_all(
        "delivery_report",
        f"""
        SELECT *
        FROM delivery_report
        WHERE ad_id IN ({placeholders})
          AND delivery_date <= ?
        ORDER BY delivery_date, delivery_id
        """,
        (*ad_ids, as_of),
    )

    scope_ids = sorted({
        row["scope_id"]
        for row in deliveries
    })

    scopes = []

    if scope_ids:
        placeholders = ",".join(
            "?" for _ in scope_ids
        )

        scopes = fetch_all(
            "case_scopes",
            f"""
            SELECT *
            FROM case_scopes
            WHERE scope_id IN ({placeholders})
            """,
            tuple(scope_ids),
        )

    delivery_ids = [
        row["delivery_id"]
        for row in deliveries
    ]

    outcomes = get_outcome_reports(
        delivery_ids, as_of
    )

    secondary = get_secondary_reports(
        delivery_ids, as_of
    )

    return {
        "ads": ads,
        "scopes": scopes,
        "deliveries": deliveries,
        "outcome_reports": resolve_outcomes(
            outcomes, as_of
        ),
        "secondary_reports": resolve_secondary(
            secondary, as_of
        ),
        "video_segments": get_video_segments(
            delivery_ids, as_of
        ),
    }


def group_comparisons(
    rows: list[dict],
) -> list[dict]:

    groups = defaultdict(list)

    for row in rows:
        groups[row["comparison_id"]].append(row)

    comparisons = []

    for comparison_id, records in groups.items():

        arms = defaultdict(list)

        for record in records:
            arms[record["arm_id"]].append(record)

        comparisons.append({
            "comparison_id": comparison_id,
            "arm_count": len(arms),
            "multiple_arms_available": len(arms) >= 2,
            "arms": dict(arms),
            "changed_elements": sorted({
                row["changed_element"]
                for row in records
            }),
            "held_fixed": sorted({
                row["held_fixed"]
                for row in records
            }),
            "assignment_methods": sorted({
                row["assignment_method"]
                for row in records
            }),
        })

    return comparisons


def get_resolved_evidence(
    case_id: str,
    sample: bool = False,
) -> dict[str, Any]:

    evidence = get_case_evidence(
        case_id,
        sample=sample,
    )

    request = evidence["request"]

    as_of = request["as_of"]
    deadline = request["decision_deadline"]

    scope_ids = [
        row["scope_id"]
        for row in evidence["scopes"]
    ]

    known_limits = get_known_limits(
        scope_ids, as_of
    )

    outcomes = resolve_outcomes(
        evidence["outcome_reports"],
        as_of,
    )

    secondary = resolve_secondary(
        evidence["secondary_reports"],
        as_of,
    )

    for row in outcomes:
        row["status"] = get_outcome_status(row)

    for row in secondary:
        row["status"] = get_secondary_status(row)

    evidence["resolved_outcomes"] = outcomes
    evidence["resolved_secondary"] = secondary

    evidence["known_ad_limits"] = known_limits

    evidence["active_ad_limits"] = resolve_limits(
        known_limits,
        as_of,
    )

    evidence["future_ad_limits"] = [
        row
        for row in known_limits
        if row["effective_on"] > as_of
    ]

    evidence["limits_effective_by_deadline"] = [
        row
        for row in known_limits
        if as_of < row["effective_on"] <= deadline
    ]

    evidence["limits_effective_after_deadline"] = [
        row
        for row in known_limits
        if row["effective_on"] > deadline
    ]

    evidence["comparisons"] = group_comparisons(
        evidence["ab_tests"]
    )

    evidence["peer_evidence"] = get_peer_evidence(
        request["campaign_id"],
        as_of,
    )

    return evidence


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--case-id",
        required=True,
    )

    parser.add_argument(
        "--sample",
        action="store_true",
    )

    parser.add_argument(
        "--full",
        action="store_true",
    )

    args = parser.parse_args()

    evidence = get_resolved_evidence(
        args.case_id,
        sample=args.sample,
    )

    if args.full:
        result = evidence

    else:
        result = {
            "case_id": args.case_id,
            "raw_outcome_reports": len(
                evidence["outcome_reports"]
            ),
            "resolved_outcomes": len(
                evidence["resolved_outcomes"]
            ),
            "raw_secondary_reports": len(
                evidence["secondary_reports"]
            ),
            "resolved_secondary": len(
                evidence["resolved_secondary"]
            ),
            "active_limits": len(
                evidence["active_ad_limits"]
            ),
            "future_limits": len(
                evidence["future_ad_limits"]
            ),
            "limits_effective_by_deadline": len(
                evidence["limits_effective_by_deadline"]
            ),
            "limits_effective_after_deadline": len(
                evidence["limits_effective_after_deadline"]
            ),
            "comparisons": len(
                evidence["comparisons"]
            ),
            "peer_ads": len(
                evidence["peer_evidence"]["ads"]
            ),
            "peer_deliveries": len(
                evidence["peer_evidence"]["deliveries"]
            ),
            "outcome_statuses": {
                status: sum(
                    row["status"] == status
                    for row in evidence["resolved_outcomes"]
                )
                for status in (
                    "confirmed",
                    "pending",
                    "unavailable",
                )
            },
        }

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
    ))
