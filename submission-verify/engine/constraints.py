
import math
import re

from engine.performance import get_case_performance
from engine.financial import is_exclusive_reservation


def calculate_spending_ceiling(
    advertisement: dict,
    budget_usd: float,
) -> dict:

    ceilings = [
        {
            "source": "request_budget",
            "amount_usd": budget_usd,
        }
    ]

    scope_limit = advertisement.get(
        "scope_max_spend_usd"
    )

    ad_limit = advertisement.get(
        "ad_max_spend_usd"
    )

    capacity = advertisement.get(
        "remaining_capacity"
    )

    cpo = advertisement.get("cpo_usd")

    if scope_limit is not None:
        ceilings.append({
            "source": "scope_limit",
            "amount_usd": scope_limit,
        })

    if ad_limit is not None:
        ceilings.append({
            "source": "advertisement_limit",
            "amount_usd": ad_limit,
        })

    if capacity is not None:

        if capacity == 0:

            ceilings.append({
                "source": "remaining_capacity",
                "amount_usd": 0.0,
            })

        elif cpo is not None and cpo > 0:

            ceilings.append({
                "source": "projected_capacity_limit",
                "amount_usd": capacity * cpo,
            })

        else:

            return {
                "max_allocation_usd": None,
                "binding_constraints": [],
                "ceilings": ceilings,
                "capacity_conversion_unresolved": True,
            }

    maximum = max(
        0.0,
        min(
            row["amount_usd"]
            for row in ceilings
        ),
    )

    binding = [
        row["source"]
        for row in ceilings
        if math.isclose(
            row["amount_usd"],
            maximum,
            abs_tol=1e-9,
        )
    ]

    return {
        "max_allocation_usd": maximum,
        "binding_constraints": binding,
        "ceilings": ceilings,
        "capacity_conversion_unresolved": False,
    }


def evaluate_eligibility(
    advertisement: dict,
    request: dict,
) -> dict:

    blockers = []
    review_reasons = []

    if not advertisement["client_ad"]:
        blockers.append("not_client_advertisement")

    if not advertisement["scope_eligible"]:
        blockers.append("scope_not_eligible")

    outcome = advertisement["outcome"]
    secondary = advertisement["secondary"]

    if outcome["status"] != "confirmed":

        review_reasons.append(
            "outcome_" + outcome["status"]
        )

    elif outcome["total_outcomes"] == 0:

        blockers.append("zero_confirmed_outcomes")

    elif advertisement["cpo_usd"] is None:

        review_reasons.append("undefined_cpo")

    elif advertisement["cpo_usd"] <= 0:

        review_reasons.append(
            "historical_efficiency_requires_review"
        )

    if request.get("secondary_metric"):

        if secondary["status"] != "confirmed":

            review_reasons.append(
                "secondary_" + secondary["status"]
            )

        elif secondary["meets_limit"] is False:

            blockers.append(
                "secondary_constraint_failed"
            )

        elif secondary["meets_limit"] is None:

            review_reasons.append(
                "secondary_constraint_unresolved"
            )

    ceiling = calculate_spending_ceiling(
        advertisement,
        request["budget_usd"],
    )

    if ceiling["capacity_conversion_unresolved"]:

        review_reasons.append(
            "capacity_conversion_unresolved"
        )

    maximum = ceiling["max_allocation_usd"]

    if maximum is not None and maximum <= 0:

        blockers.append(
            "no_available_spending_capacity"
        )

    if request["objective"] == "net_value":

        financial = advertisement.get("financial")

        if financial is None:

            review_reasons.append(
                "financial_terms_unresolved"
            )

        elif financial["mode"] == "exclusive_reservation":

            projected_net = financial.get(
                "projected_net_contribution_usd"
            )

            reservation_price = financial.get(
                "reservation_price_usd"
            )

            if projected_net is None:

                review_reasons.append(
                    "projected_net_value_unresolved"
                )

            elif projected_net <= 0:

                blockers.append(
                    "non_positive_projected_net_value"
                )

            if reservation_price is None:

                review_reasons.append(
                    "reservation_price_unresolved"
                )

            elif maximum is None:

                review_reasons.append(
                    "reservation_capacity_unresolved"
                )

            elif maximum < reservation_price:

                blockers.append(
                    "insufficient_full_reservation_capacity"
                )

        elif is_exclusive_reservation(request):

            review_reasons.append(
                "exclusive_reservation_terms_unresolved"
            )

        else:

            contribution = financial.get(
                "historical_net_contribution_usd"
            )

            if contribution is None:

                review_reasons.append(
                    "historical_net_contribution_unresolved"
                )

            elif contribution <= 0:

                blockers.append(
                    "nonpositive_historical_net_contribution"
                )

    minimum_match = re.search(
        r"require at least (\d+) confirmed outcomes",
        request.get("question", ""),
        re.IGNORECASE,
    )

    if minimum_match:

        minimum = int(minimum_match.group(1))

        confirmed = outcome.get(
            "confirmed_outcomes"
        )

        if outcome["status"] != "confirmed":

            review_reasons.append(
                "minimum_evidence_unresolved"
            )

        elif confirmed is None:

            review_reasons.append(
                "minimum_evidence_unresolved"
            )

        elif confirmed < minimum:

            blockers.append(
                "minimum_confirmed_outcomes_not_met"
            )

    if blockers:

        status = "blocked"

    elif review_reasons:

        status = "review_required"

    else:

        status = "eligible"

    return {
        "ad_variant_id": advertisement["ad_variant_id"],
        "scope_id": advertisement["scope_id"],
        "region": advertisement["scope"]["region"],
        "status": status,
        "blockers": blockers,
        "review_reasons": review_reasons,
        "max_allocation_usd": maximum,
        "binding_constraints": ceiling[
            "binding_constraints"
        ],
        "ceilings": ceiling["ceilings"],
        "cpo_usd": advertisement["cpo_usd"],
        "confirmed_outcomes": outcome[
            "confirmed_outcomes"
        ],
        "secondary_value": secondary["value"],
        "secondary_limit_met": secondary["meets_limit"],
        "net_contribution_usd": advertisement[
            "net_contribution_usd"
        ],
        "remaining_capacity": advertisement[
            "remaining_capacity"
        ],
    }


def evaluate_case_constraints(
    performance: dict,
) -> dict:

    request = performance["request"]

    candidates = [
        evaluate_eligibility(
            advertisement,
            request,
        )
        for advertisement in performance[
            "advertisements"
        ]
    ]

    eligible = [
        row for row in candidates
        if row["status"] == "eligible"
    ]

    blocked = [
        row for row in candidates
        if row["status"] == "blocked"
    ]

    review_required = [
        row for row in candidates
        if row["status"] == "review_required"
    ]

    return {
        "case_id": request["case_id"],
        "objective": request["objective"],
        "budget_usd": request["budget_usd"],
        "candidate_count": len(candidates),
        "eligible_count": len(eligible),
        "blocked_count": len(blocked),
        "review_required_count": len(review_required),
        "candidates": candidates,
    }


def get_case_constraints(
    case_id: str,
    sample: bool = False,
) -> dict:

    performance = get_case_performance(
        case_id,
        sample=sample,
    )

    return evaluate_case_constraints(
        performance
    )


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

    args = parser.parse_args()

    result = get_case_constraints(
        args.case_id,
        sample=args.sample,
    )

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    ))
