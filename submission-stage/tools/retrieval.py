
from typing import Any

from tools.database import fetch_all
from tools.requests import get_request
from tools.briefs import get_brief_evidence


def get_case_scopes(case_id: str) -> list[dict]:
    return fetch_all(
        "case_scopes",
        """
        SELECT *
        FROM case_scopes
        WHERE case_id = ?
        ORDER BY scope_id
        """,
        (case_id,),
    )


def get_campaign_ads(campaign_id: str) -> list[dict]:
    return fetch_all(
        "ads",
        """
        SELECT *
        FROM ads
        WHERE campaign_id = ?
        ORDER BY ad_id
        """,
        (campaign_id,),
    )


def get_ads_by_ids(ad_ids: list[str]) -> list[dict]:
    if not ad_ids:
        return []

    placeholders = ",".join("?" for _ in ad_ids)

    return fetch_all(
        "ads",
        f"""
        SELECT *
        FROM ads
        WHERE ad_id IN ({placeholders})
        ORDER BY ad_id
        """,
        tuple(ad_ids),
    )


def get_deliveries(
    scope_ids: list[str],
    as_of: str,
) -> list[dict]:

    if not scope_ids:
        return []

    placeholders = ",".join("?" for _ in scope_ids)

    return fetch_all(
        "delivery_report",
        f"""
        SELECT *
        FROM delivery_report
        WHERE scope_id IN ({placeholders})
          AND delivery_date <= ?
        ORDER BY delivery_date, delivery_id
        """,
        (*scope_ids, as_of),
    )


def get_outcome_reports(
    delivery_ids: list[str],
    as_of: str,
) -> list[dict]:

    if not delivery_ids:
        return []

    placeholders = ",".join("?" for _ in delivery_ids)

    return fetch_all(
        "outcome_reports",
        f"""
        SELECT *
        FROM outcome_reports
        WHERE delivery_id IN ({placeholders})
          AND reported_on <= ?
        ORDER BY delivery_id, event, reported_on
        """,
        (*delivery_ids, as_of),
    )


def get_secondary_reports(
    delivery_ids: list[str],
    as_of: str,
) -> list[dict]:

    if not delivery_ids:
        return []

    placeholders = ",".join("?" for _ in delivery_ids)

    return fetch_all(
        "secondary_reports",
        f"""
        SELECT *
        FROM secondary_reports
        WHERE delivery_id IN ({placeholders})
          AND reported_on <= ?
        ORDER BY delivery_id, metric, reported_on
        """,
        (*delivery_ids, as_of),
    )


def get_ad_limits(
    scope_ids: list[str],
    as_of: str,
) -> list[dict]:

    if not scope_ids:
        return []

    placeholders = ",".join("?" for _ in scope_ids)

    return fetch_all(
        "ad_limits",
        f"""
        SELECT *
        FROM ad_limits
        WHERE scope_id IN ({placeholders})
          AND effective_on <= ?
          AND reported_on <= ?
        ORDER BY scope_id, ad_id, effective_on, reported_on
        """,
        (*scope_ids, as_of, as_of),
    )


def get_ab_tests(
    delivery_ids: list[str],
    as_of: str,
) -> list[dict]:

    if not delivery_ids:
        return []

    placeholders = ",".join("?" for _ in delivery_ids)

    return fetch_all(
        "ab_tests",
        f"""
        SELECT *
        FROM ab_tests
        WHERE delivery_id IN ({placeholders})
          AND reported_on <= ?
        ORDER BY comparison_id, arm_id, delivery_id
        """,
        (*delivery_ids, as_of),
    )


def get_video_segments(
    delivery_ids: list[str],
    as_of: str,
) -> list[dict]:

    if not delivery_ids:
        return []

    placeholders = ",".join("?" for _ in delivery_ids)

    return fetch_all(
        "video_segment_metrics",
        f"""
        SELECT *
        FROM video_segment_metrics
        WHERE delivery_id IN ({placeholders})
          AND reported_on <= ?
        ORDER BY delivery_id, segment_start_ms, reported_on
        """,
        (*delivery_ids, as_of),
    )


def get_case_evidence(
    case_id: str,
    sample: bool = False,
) -> dict[str, Any]:

    request = get_request(case_id, sample=sample)
    as_of = request.as_of

    brief = get_brief_evidence(request.campaign_id)

    scopes = get_case_scopes(case_id)

    scope_ids = [
        scope["scope_id"]
        for scope in scopes
    ]

    deliveries = get_deliveries(scope_ids, as_of)

    delivery_ids = [
        delivery["delivery_id"]
        for delivery in deliveries
    ]

    campaign_ads = get_campaign_ads(
        request.campaign_id
    )

    ad_ids = sorted({
        delivery["ad_id"]
        for delivery in deliveries
    })

    delivery_ads = get_ads_by_ids(ad_ids)

    ads_by_id = {
        ad["ad_id"]: ad
        for ad in campaign_ads + delivery_ads
    }

    outcomes = get_outcome_reports(
        delivery_ids, as_of
    )

    secondary = get_secondary_reports(
        delivery_ids, as_of
    )

    limits = get_ad_limits(scope_ids, as_of)

    comparisons = get_ab_tests(
        delivery_ids, as_of
    )

    segments = get_video_segments(
        delivery_ids, as_of
    )

    return {
        "request": request.to_dict(),
        "campaign_brief": brief,
        "scopes": scopes,
        "ads": list(ads_by_id.values()),
        "deliveries": deliveries,
        "outcome_reports": outcomes,
        "secondary_reports": secondary,
        "ad_limits": limits,
        "ab_tests": comparisons,
        "video_segments": segments,
    }


def summarize_evidence(evidence: dict) -> dict:

    return {
        "case_id": evidence["request"]["case_id"],
        "campaign_id": evidence["request"]["campaign_id"],
        "as_of": evidence["request"]["as_of"],
        "budget_usd": evidence["request"]["budget_usd"],
        "objective": evidence["request"]["objective"],
        "scopes": len(evidence["scopes"]),
        "eligible_scopes": sum(
            scope["eligible"] == 1
            for scope in evidence["scopes"]
        ),
        "ads": len(evidence["ads"]),
        "deliveries": len(evidence["deliveries"]),
        "outcome_reports": len(evidence["outcome_reports"]),
        "secondary_reports": len(evidence["secondary_reports"]),
        "ad_limits": len(evidence["ad_limits"]),
        "ab_tests": len(evidence["ab_tests"]),
        "video_segments": len(evidence["video_segments"]),
    }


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

    evidence = get_case_evidence(
        args.case_id,
        sample=args.sample,
    )

    if args.full:
        result = evidence
    else:
        result = summarize_evidence(evidence)

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
    ))
