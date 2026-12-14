
from collections import defaultdict

from tools.evidence import (
    get_resolved_evidence,
    get_outcome_status,
)

from engine.performance import (
    aggregate_ad_performance,
    aggregate_outcomes,
    aggregate_secondary,
    index_outcomes,
    index_secondary,
)

from engine.metrics import (
    calculate_cpo,
    calculate_ctr,
    calculate_conversion_rate,
)


def analyze_reporting_window(
    advertisement: dict,
    deadline: str,
) -> dict:

    outcome = advertisement["outcome"]
    secondary = advertisement["secondary"]

    confirmed_spend = outcome[
        "confirmed_delivery_spend_usd"
    ]

    confirmed_outcomes = outcome[
        "confirmed_outcomes"
    ]

    confirmed_window_cpo = calculate_cpo(
        confirmed_spend,
        confirmed_outcomes,
    )

    settlement_dates = sorted(set(
        outcome["settlement_dates"]
        + secondary["settlement_dates"]
    ))

    return {
        "ad_variant_id": advertisement["ad_variant_id"],
        "scope_id": advertisement["scope_id"],

        "outcome_status": outcome["status"],
        "secondary_status": secondary["status"],

        "total_spend_usd":
            advertisement["spend_usd"],

        "confirmed_window_spend_usd":
            confirmed_spend,

        "confirmed_outcomes":
            confirmed_outcomes,

        "confirmed_window_cpo_usd":
            confirmed_window_cpo,

        "confirmed_deliveries":
            outcome["confirmed_deliveries"],

        "total_deliveries":
            outcome["total_deliveries"],

        "pending_delivery_ids":
            outcome["pending_delivery_ids"],

        "unavailable_delivery_ids":
            outcome["unavailable_delivery_ids"],

        "settlement_dates": settlement_dates,

        "settlements_by_deadline": [
            date for date in settlement_dates
            if date <= deadline
        ],

        "settlements_after_deadline": [
            date for date in settlement_dates
            if date > deadline
        ],

        "measurement_definitions":
            outcome["measurement_definitions"],

        "outcome_report_ids":
            outcome["report_ids"],

        "secondary_report_ids":
            secondary["report_ids"],

        "requires_interpretation": (
            outcome["status"] != "confirmed"
            or secondary["status"] != "confirmed"
        ),
    }


def calculate_group_metrics(
    deliveries: list[dict],
    outcomes: dict,
    secondary: dict,
    request: dict,
) -> dict:

    spend = sum(
        row["spend_usd"]
        for row in deliveries
    )

    clicks = sum(
        row["clicks"]
        for row in deliveries
    )

    impressions = sum(
        row["impressions"]
        for row in deliveries
    )

    outcome = aggregate_outcomes(
        deliveries,
        outcomes,
        request["success_event"],
    )

    secondary_result = aggregate_secondary(
        deliveries,
        secondary,
        request["secondary_metric"],
        request["secondary_operator"],
        request["secondary_limit_pct"],
    )

    confirmed_total = outcome["total_outcomes"]

    return {
        "delivery_ids": sorted({
            row["delivery_id"]
            for row in deliveries
        }),

        "spend_usd": spend,
        "clicks": clicks,
        "impressions": impressions,

        "ctr_pct": calculate_ctr(
            clicks,
            impressions,
        ),

        "cpo_usd": calculate_cpo(
            spend,
            confirmed_total,
        ),

        "conversion_rate_pct":
            calculate_conversion_rate(
                confirmed_total,
                clicks,
            ),

        "outcome": outcome,
        "secondary": secondary_result,
    }


def analyze_comparisons(
    evidence: dict,
) -> list[dict]:

    request = evidence["request"]

    deliveries = {
        row["delivery_id"]: row
        for row in evidence["deliveries"]
    }

    ads = {
        row["ad_id"]: row
        for row in evidence["ads"]
    }

    scopes = {
        row["scope_id"]: row
        for row in evidence["scopes"]
    }

    outcomes = index_outcomes(
        evidence["resolved_outcomes"]
    )

    secondary = index_secondary(
        evidence["resolved_secondary"]
    )

    results = []

    for comparison in evidence["comparisons"]:

        arms = []

        for arm_id, records in sorted(
            comparison["arms"].items()
        ):

            delivery_ids = sorted({
                row["delivery_id"]
                for row in records
            })

            arm_deliveries = [
                deliveries[delivery_id]
                for delivery_id in delivery_ids
                if delivery_id in deliveries
            ]

            metrics = calculate_group_metrics(
                arm_deliveries,
                outcomes,
                secondary,
                request,
            )

            ad_ids = sorted({
                row["ad_id"]
                for row in arm_deliveries
            })

            scope_ids = sorted({
                row["scope_id"]
                for row in arm_deliveries
            })

            arms.append({
                "arm_id": arm_id,
                "ad_variant_ids": ad_ids,
                "scope_ids": scope_ids,

                "advertisements": [
                    ads[ad_id]
                    for ad_id in ad_ids
                    if ad_id in ads
                ],

                "scopes": [
                    scopes[scope_id]
                    for scope_id in scope_ids
                    if scope_id in scopes
                ],

                "changed_elements": sorted({
                    row["changed_element"]
                    for row in records
                }),

                "held_fixed": sorted({
                    row["held_fixed"]
                    for row in records
                }),

                "metrics": metrics,
            })

        measurable_arms = [
            arm for arm in arms
            if arm["metrics"]["cpo_usd"] is not None
        ]

        lowest_cpo_arm = None

        if (
            len(arms) >= 2
            and len(measurable_arms) == len(arms)
        ):

            lowest_cpo_arm = min(
                measurable_arms,
                key=lambda arm: (
                    arm["metrics"]["cpo_usd"],
                    arm["arm_id"],
                ),
            )["arm_id"]

        results.append({
            "comparison_id":
                comparison["comparison_id"],

            "arm_count": len(arms),

            "multiple_arms_available":
                len(arms) >= 2,

            "assignment_methods":
                comparison["assignment_methods"],

            "changed_elements":
                comparison["changed_elements"],

            "held_fixed":
                comparison["held_fixed"],

            "arms": arms,

            "lowest_observed_cpo_arm":
                lowest_cpo_arm,

            "causal_interpretation_required": True,
        })

    return results


def analyze_peer_benchmarks(
    evidence: dict,
) -> list[dict]:

    request = evidence["request"]
    peer = evidence["peer_evidence"]

    ads = {
        row["ad_id"]: row
        for row in peer["ads"]
    }

    scopes = {
        row["scope_id"]: row
        for row in peer["scopes"]
    }

    outcomes = index_outcomes(
        peer["outcome_reports"]
    )

    secondary = index_secondary(
        peer["secondary_reports"]
    )

    groups = defaultdict(list)

    for delivery in peer["deliveries"]:

        key = (
            delivery["ad_id"],
            delivery["scope_id"],
        )

        groups[key].append(delivery)

    results = []

    for (ad_id, scope_id), deliveries in sorted(
        groups.items()
    ):

        ad = ads[ad_id]
        scope = scopes[scope_id]

        metrics = calculate_group_metrics(
            deliveries,
            outcomes,
            secondary,
            request,
        )

        results.append({
            "ad_variant_id": ad_id,
            "scope_id": scope_id,
            "brand": ad["brand"],
            "ad_source": "peer",
            "scope": scope,
            "ad_copy": ad["ad_copy"],
            "cta": ad["cta"],
            "media_path": ad["media_path"],
            "metrics": metrics,
            "allocation_allowed": False,
            "comparability_review_required": True,
        })

    return results


def analyze_case(
    case_id: str,
    sample: bool = False,
) -> dict:

    evidence = get_resolved_evidence(
        case_id,
        sample=sample,
    )

    request = evidence["request"]

    advertisements = aggregate_ad_performance(
        evidence
    )

    windows = [
        analyze_reporting_window(
            advertisement,
            request["decision_deadline"],
        )
        for advertisement in advertisements
    ]

    comparisons = analyze_comparisons(
        evidence
    )

    peers = analyze_peer_benchmarks(
        evidence
    )

    return {
        "request": request,

        "reporting_windows": windows,

        "comparisons": comparisons,

        "peer_benchmarks": peers,

        "summary": {
            "advertisement_scope_count":
                len(advertisements),

            "reporting_review_count": sum(
                row["requires_interpretation"]
                for row in windows
            ),

            "comparison_count":
                len(comparisons),

            "peer_benchmark_count":
                len(peers),
        },
    }


def summarize_analysis(result: dict) -> dict:

    return {
        "case_id": result["request"]["case_id"],

        **result["summary"],

        "reporting_reviews": [
            row for row in result["reporting_windows"]
            if row["requires_interpretation"]
        ],

        "comparisons": [
            {
                "comparison_id":
                    row["comparison_id"],

                "arm_count":
                    row["arm_count"],

                "changed_elements":
                    row["changed_elements"],

                "held_fixed":
                    row["held_fixed"],

                "lowest_observed_cpo_arm":
                    row["lowest_observed_cpo_arm"],

                "arms": [
                    {
                        "arm_id": arm["arm_id"],

                        "ad_variant_ids":
                            arm["ad_variant_ids"],

                        "cpo_usd":
                            arm["metrics"]["cpo_usd"],

                        "outcomes":
                            arm["metrics"]["outcome"][
                                "confirmed_outcomes"
                            ],

                        "secondary_value":
                            arm["metrics"]["secondary"][
                                "value"
                            ],
                    }
                    for arm in row["arms"]
                ],
            }
            for row in result["comparisons"]
        ],

        "peer_benchmarks": [
            {
                "ad_variant_id":
                    row["ad_variant_id"],

                "scope_id":
                    row["scope_id"],

                "brand":
                    row["brand"],

                "cpo_usd":
                    row["metrics"]["cpo_usd"],

                "outcome_status":
                    row["metrics"]["outcome"]["status"],

                "allocation_allowed": False,
            }
            for row in result["peer_benchmarks"]
        ],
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

    result = analyze_case(
        args.case_id,
        sample=args.sample,
    )

    output = (
        result
        if args.full
        else summarize_analysis(result)
    )

    print(json.dumps(
        output,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    ))
