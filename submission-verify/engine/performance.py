
from collections import defaultdict
from typing import Any
from engine.financial import enrich_financial_metrics

from tools.evidence import (
    get_resolved_evidence,
    get_outcome_status,
    get_secondary_status,
)

from engine.metrics import (
    calculate_ctr,
    calculate_cpc,
    calculate_cpm,
    calculate_cpo,
    calculate_conversion_rate,
    calculate_secondary_rate,
    calculate_net_contribution,
    calculate_video_retention,
    calculate_video_dropoff,
    meets_secondary_limit,
)


def aggregate_status(statuses: list[str]) -> str:

    if not statuses:
        return "unavailable"

    if all(status == "confirmed" for status in statuses):
        return "confirmed"

    if "confirmed" in statuses:
        return "partial_window"

    if "pending" in statuses:
        return "pending"

    return "unavailable"


def sum_optional(values: list) -> int | float | None:

    if not values:
        return None

    if any(value is None for value in values):
        return None

    return sum(values)


def index_outcomes(rows: list[dict]) -> dict:

    return {
        (row["delivery_id"], row["event"]): row
        for row in rows
    }


def index_secondary(rows: list[dict]) -> dict:

    indexed = defaultdict(list)

    for row in rows:
        key = (
            row["delivery_id"],
            row["metric"],
        )

        indexed[key].append(row)

    return indexed


def aggregate_outcomes(
    deliveries: list[dict],
    outcomes: dict,
    success_event: str,
) -> dict:

    reports = []
    statuses = []
    confirmed_counts = []
    confirmed_spend = 0.0
    pending_delivery_ids = []
    unavailable_delivery_ids = []

    for delivery in deliveries:

        delivery_id = delivery["delivery_id"]

        report = outcomes.get(
            (delivery_id, success_event)
        )

        status = get_outcome_status(report)

        statuses.append(status)

        if report is not None:
            reports.append(report)

        if status == "confirmed":

            confirmed_counts.append(
                report["count"]
            )

            confirmed_spend += delivery["spend_usd"]

        elif status == "pending":

            pending_delivery_ids.append(delivery_id)

        else:

            unavailable_delivery_ids.append(delivery_id)

    status = aggregate_status(statuses)

    confirmed_outcomes = (
        sum(confirmed_counts)
        if confirmed_counts
        else None
    )

    total_outcomes = (
        confirmed_outcomes
        if status == "confirmed"
        else None
    )

    return {
        "event": success_event,
        "status": status,
        "total_outcomes": total_outcomes,
        "confirmed_outcomes": confirmed_outcomes,
        "confirmed_delivery_spend_usd": confirmed_spend,
        "confirmed_deliveries": len(confirmed_counts),
        "total_deliveries": len(deliveries),
        "pending_delivery_ids": pending_delivery_ids,
        "unavailable_delivery_ids": unavailable_delivery_ids,
        "report_ids": [
            row["report_id"]
            for row in reports
        ],
        "settlement_dates": sorted({
            row["settles_on"]
            for row in reports
            if row.get("settles_on")
        }),
        "measurement_definitions": sorted({
            row["measurement_definition"]
            for row in reports
            if row.get("measurement_definition")
        }),
    }


def aggregate_secondary(
    deliveries: list[dict],
    secondary_index: dict,
    metric: str,
    comparison_operator: str,
    limit: float | None,
) -> dict:

    result = {
        "name": metric or None,
        "status": "unavailable",
        "value": None,
        "numerator": None,
        "denominator": None,
        "window_days": None,
        "operator": comparison_operator or None,
        "limit_pct": limit,
        "meets_limit": None,
        "report_ids": [],
        "settlement_dates": [],
        "warnings": [],
    }

    if not metric:
        return result

    reports = []
    statuses = []

    for delivery in deliveries:

        delivery_id = delivery["delivery_id"]

        candidates = secondary_index.get(
            (delivery_id, metric),
            [],
        )

        if not candidates:
            statuses.append("unavailable")
            continue

        reports.extend(candidates)

        if len(candidates) > 1:

            statuses.append("unavailable")

            result["warnings"].append(
                f"Multiple reporting windows for {delivery_id}"
            )

            continue

        statuses.append(
            get_secondary_status(candidates[0])
        )

    result["report_ids"] = [
        row["report_id"]
        for row in reports
    ]

    result["settlement_dates"] = sorted({
        row["settles_on"]
        for row in reports
        if row.get("settles_on")
    })

    windows = {
        row["window_days"]
        for row in reports
    }

    result["status"] = aggregate_status(statuses)

    if len(windows) > 1:

        result["status"] = "unavailable"

        result["warnings"].append(
            "Incompatible secondary reporting windows"
        )

        return result

    if windows:
        result["window_days"] = next(iter(windows))

    if result["status"] != "confirmed":
        return result

    numerator = sum(
        row["numerator"]
        for row in reports
    )

    denominator = sum(
        row["denominator"]
        for row in reports
    )

    value = calculate_secondary_rate(
        numerator,
        denominator,
    )

    result["numerator"] = numerator
    result["denominator"] = denominator
    result["value"] = value

    if value is None:

        result["status"] = "unavailable"

        return result

    result["meets_limit"] = meets_secondary_limit(
        value,
        comparison_operator,
        limit,
    )

    return result


def aggregate_video_segments(
    segments: list[dict],
    delivery_ids: set[str],
) -> list[dict]:

    results = []

    for row in segments:

        if row["delivery_id"] not in delivery_ids:
            continue

        start = row["playbacks_at_start"]
        end = row["playbacks_at_end"]

        results.append({
            "segment_report_id": row["segment_report_id"],
            "delivery_id": row["delivery_id"],
            "segment_start_ms": row["segment_start_ms"],
            "segment_end_ms": row["segment_end_ms"],
            "playbacks_at_start": start,
            "playbacks_at_end": end,
            "retention_pct": calculate_video_retention(
                start, end
            ),
            "dropoff_pct": calculate_video_dropoff(
                start, end
            ),
            "cta_clicks": row["cta_clicks"],
            "reported_on": row["reported_on"],
        })

    return results


def aggregate_ad_performance(
    evidence: dict[str, Any],
) -> list[dict]:

    request = evidence["request"]

    scopes = {
        row["scope_id"]: row
        for row in evidence["scopes"]
    }

    ads = {
        row["ad_id"]: row
        for row in evidence["ads"]
    }

    outcomes = index_outcomes(
        evidence["resolved_outcomes"]
    )

    secondary = index_secondary(
        evidence["resolved_secondary"]
    )

    limits = {
        (row["scope_id"], row["ad_id"]): row
        for row in evidence["active_ad_limits"]
    }

    delivery_groups = defaultdict(list)

    for delivery in evidence["deliveries"]:

        key = (
            delivery["scope_id"],
            delivery["ad_id"],
        )

        delivery_groups[key].append(delivery)

    results = []

    for (scope_id, ad_id), deliveries in sorted(
        delivery_groups.items()
    ):

        scope = scopes[scope_id]
        ad = ads[ad_id]

        spend = sum(
            row["spend_usd"]
            for row in deliveries
        )

        impressions = sum(
            row["impressions"]
            for row in deliveries
        )

        clicks = sum(
            row["clicks"]
            for row in deliveries
        )

        interactions = sum_optional([
            row["interactions"]
            for row in deliveries
        ])

        video_starts = sum_optional([
            row["video_starts"]
            for row in deliveries
        ])

        outcome = aggregate_outcomes(
            deliveries,
            outcomes,
            request["success_event"],
        )

        secondary_metric = aggregate_secondary(
            deliveries,
            secondary,
            request["secondary_metric"],
            request["secondary_operator"],
            request["secondary_limit_pct"],
        )

        confirmed_outcomes = outcome[
            "total_outcomes"
        ]

        cpo = calculate_cpo(
            spend,
            confirmed_outcomes,
        )

        net_contribution = calculate_net_contribution(
            confirmed_outcomes,
            spend,
            request["outcome_value_usd"],
            request["incentive_cost_usd"],
        )

        active_limit = limits.get(
            (scope_id, ad_id)
        )

        delivery_ids = {
            row["delivery_id"]
            for row in deliveries
        }

        result = {
            "ad_variant_id": ad_id,
            "scope_id": scope_id,
            "campaign_id": ad["campaign_id"],
            "brand": ad["brand"],
            "ad_source": ad["ad_source"],
            "scope": scope,
            "ad_copy": ad["ad_copy"],
            "cta": ad["cta"],
            "media_path": ad["media_path"],

            "scope_eligible": scope["eligible"] == 1,

            "client_ad": (
                ad["ad_source"] == "campaign"
                and ad["campaign_id"] == request["campaign_id"]
            ),

            "delivery_count": len(deliveries),
            "delivery_ids": sorted(delivery_ids),

            "spend_usd": spend,
            "impressions": impressions,
            "clicks": clicks,
            "interactions": interactions,
            "video_starts": video_starts,

            "ctr_pct": calculate_ctr(
                clicks, impressions
            ),

            "cpc_usd": calculate_cpc(
                spend, clicks
            ),

            "cpm_usd": calculate_cpm(
                spend, impressions
            ),

            "cpo_usd": cpo,

            "conversion_rate_pct":
                calculate_conversion_rate(
                    confirmed_outcomes,
                    clicks,
                ),

            "net_contribution_usd": net_contribution,

            "outcome": outcome,

            "secondary": secondary_metric,

            "scope_max_spend_usd":
                scope["max_spend_usd"],

            "ad_max_spend_usd": (
                active_limit["max_spend_usd"]
                if active_limit is not None
                else None
            ),

            "remaining_capacity": (
                active_limit["remaining_capacity"]
                if active_limit is not None
                else None
            ),

            "active_limit": active_limit,

            "video_segments": aggregate_video_segments(
                evidence["video_segments"],
                delivery_ids,
            ),
        }

        results.append(result)

    return enrich_financial_metrics(
    evidence["request"],
    results,
    )

def get_case_performance(
    case_id: str,
    sample: bool = False,
) -> dict:

    evidence = get_resolved_evidence(
        case_id,
        sample=sample,
    )

    performance = aggregate_ad_performance(
        evidence
    )

    return {
        "request": evidence["request"],
        "advertisements": performance,
        "advertisement_scope_count": len(performance),
        "comparisons": evidence["comparisons"],
        "peer_evidence": evidence["peer_evidence"],
        "future_ad_limits": evidence["future_ad_limits"],
    }


def summarize_performance(result: dict) -> dict:

    advertisements = []

    for row in result["advertisements"]:

        advertisements.append({
            "ad_variant_id": row["ad_variant_id"],
            "scope_id": row["scope_id"],
            "region": row["scope"]["region"],
            "scope_eligible": row["scope_eligible"],
            "client_ad": row["client_ad"],
            "spend_usd": row["spend_usd"],
            "clicks": row["clicks"],
            "confirmed_outcomes":
                row["outcome"]["confirmed_outcomes"],
            "outcome_status":
                row["outcome"]["status"],
            "cpo_usd": row["cpo_usd"],
            "net_contribution_usd":
                row["net_contribution_usd"],
            "secondary_value":
                row["secondary"]["value"],
            "secondary_status":
                row["secondary"]["status"],
            "secondary_limit_met":
                row["secondary"]["meets_limit"],
            "scope_max_spend_usd":
                row["scope_max_spend_usd"],
            "ad_max_spend_usd":
                row["ad_max_spend_usd"],
            "remaining_capacity":
                row["remaining_capacity"],
        })

    return {
        "case_id": result["request"]["case_id"],
        "objective": result["request"]["objective"],
        "budget_usd": result["request"]["budget_usd"],
        "advertisement_scope_count":
            result["advertisement_scope_count"],
        "advertisements": advertisements,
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

    result = get_case_performance(
        args.case_id,
        sample=args.sample,
    )

    output = (
        result
        if args.full
        else summarize_performance(result)
    )

    print(json.dumps(
        output,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    ))
