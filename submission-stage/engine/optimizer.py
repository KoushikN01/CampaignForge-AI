import argparse
import json

from decimal import Decimal, ROUND_DOWN

from engine.financial import is_exclusive_reservation
from engine.performance import get_case_performance
from engine.constraints import evaluate_case_constraints


SUPPORTED_OBJECTIVES = {
    "cost_per_outcome",
    "max_confirmed_outcomes",
    "net_value",
}


def to_cents(value):

    if value is None:
        return None

    amount = Decimal(str(value))

    if not amount.is_finite() or amount < 0:
        raise ValueError(f"Invalid monetary value: {value}")

    return int(
        (amount * 100).to_integral_value(
            rounding=ROUND_DOWN
        )
    )


def from_cents(value):

    return float(
        Decimal(value) / Decimal(100)
    )


def get_candidate_score(advertisement, objective):

    cpo = advertisement.get("cpo_usd")

    if cpo is None or cpo <= 0:
        return None

    if objective in {
        "cost_per_outcome",
        "max_confirmed_outcomes",
    }:

        return 1.0 / cpo

    if objective == "net_value":

        financial = advertisement.get("financial")

        if financial is None:
            return None

        if financial["mode"] == "exclusive_reservation":

            score = financial.get(
                "projected_net_contribution_usd"
            )

        else:

            score = financial.get(
                "net_contribution_per_dollar"
            )

        if score is None or score <= 0:
            return None

        return score

    raise ValueError(
        f"Unsupported objective: {objective}"
    )


def optimize_budget(performance):

    request = performance["request"]

    objective = request["objective"]

    exclusive = is_exclusive_reservation(request)

    if objective not in SUPPORTED_OBJECTIVES:

        raise ValueError(
            f"Unsupported objective: {objective}"
        )

    budget_cents = to_cents(
        request["budget_usd"]
    )

    remaining_budget = budget_cents

    constraints = evaluate_case_constraints(
        performance
    )

    constraint_index = {
        (
            candidate["scope_id"],
            candidate["ad_variant_id"],
        ): candidate

        for candidate in constraints["candidates"]
    }

    scope_remaining = {}
    eligible_candidates = []
    excluded_candidates = []

    for ad in performance["advertisements"]:

        scope_id = ad["scope_id"]
        ad_id = ad["ad_variant_id"]

        key = (scope_id, ad_id)

        candidate = constraint_index[key]

        scope_cap = ad.get(
            "scope_max_spend_usd"
        )

        scope_cap_cents = (
            to_cents(scope_cap)
            if scope_cap is not None
            else budget_cents
        )

        if scope_id in scope_remaining:

            scope_remaining[scope_id] = min(
                scope_remaining[scope_id],
                scope_cap_cents,
            )

        else:

            scope_remaining[scope_id] = (
                scope_cap_cents
            )

        if candidate["status"] != "eligible":

            excluded_candidates.append({
                "ad_variant_id": ad_id,
                "scope_id": scope_id,
                "status": candidate["status"],
                "blockers": candidate["blockers"],
                "review_reasons":
                    candidate["review_reasons"],
                "financial": ad.get("financial"),
            })

            continue

        ceiling = candidate.get(
            "max_allocation_usd"
        )

        score = get_candidate_score(
            ad,
            objective,
        )

        if ceiling is None or score is None:

            excluded_candidates.append({
                "ad_variant_id": ad_id,
                "scope_id": scope_id,
                "status": "review_required",
                "reason": (
                    "Allocation ceiling or objective "
                    "score could not be determined."
                ),
                "financial": ad.get("financial"),
            })

            continue

        ceiling_cents = to_cents(ceiling)

        if ceiling_cents <= 0:

            excluded_candidates.append({
                "ad_variant_id": ad_id,
                "scope_id": scope_id,
                "status": "blocked",
                "reason": "No available spending room.",
                "financial": ad.get("financial"),
            })

            continue

        if exclusive:

            financial = ad.get("financial")

            if (
                financial is None
                or financial.get("mode")
                != "exclusive_reservation"
            ):

                excluded_candidates.append({
                    "ad_variant_id": ad_id,
                    "scope_id": scope_id,
                    "status": "review_required",
                    "reason": (
                        "Exclusive reservation terms "
                        "could not be resolved."
                    ),
                })

                continue

            reservation_price = financial.get(
                "reservation_price_usd"
            )

            if reservation_price is None:

                excluded_candidates.append({
                    "ad_variant_id": ad_id,
                    "scope_id": scope_id,
                    "status": "review_required",
                    "reason": (
                        "Reservation price is unavailable."
                    ),
                })

                continue

            reservation_cents = to_cents(
                reservation_price
            )

            if reservation_cents != budget_cents:

                excluded_candidates.append({
                    "ad_variant_id": ad_id,
                    "scope_id": scope_id,
                    "status": "blocked",
                    "reason": (
                        "Reservation price does not match "
                        "the full request budget."
                    ),
                    "financial": financial,
                })

                continue

            if (
                ceiling_cents < reservation_cents
                or scope_remaining[scope_id]
                < reservation_cents
            ):

                excluded_candidates.append({
                    "ad_variant_id": ad_id,
                    "scope_id": scope_id,
                    "status": "blocked",
                    "reason": (
                        "Insufficient capacity for "
                        "the full reservation."
                    ),
                    "financial": financial,
                })

                continue

        eligible_candidates.append({
            "advertisement": ad,
            "candidate": candidate,
            "score": score,
            "ceiling_cents": ceiling_cents,
        })

    eligible_candidates.sort(
        key=lambda item: (
            -item["score"],
            item["advertisement"]["scope_id"],
            item["advertisement"]["ad_variant_id"],
        )
    )

    allocations = []
    allocation_details = []

    for item in eligible_candidates:

        if remaining_budget <= 0:
            break

        ad = item["advertisement"]

        scope_id = ad["scope_id"]
        ad_id = ad["ad_variant_id"]

        allocation_cents = min(
            remaining_budget,
            scope_remaining[scope_id],
            item["ceiling_cents"],
        )

        if allocation_cents <= 0:
            continue

        if exclusive:

            if allocation_cents != budget_cents:
                continue

        remaining_budget -= allocation_cents

        scope_remaining[scope_id] -= (
            allocation_cents
        )

        amount = from_cents(
            allocation_cents
        )

        financial = ad.get("financial")

        if exclusive:

            projected_outcomes = financial[
                "projected_whole_outcomes"
            ]

            projected_net = financial[
                "projected_net_contribution_usd"
            ]

        else:

            projected_outcomes = round(
                amount / ad["cpo_usd"],
                4,
            )

            projected_net = None

            if financial is not None:

                efficiency = financial.get(
                    "net_contribution_per_dollar"
                )

                if efficiency is not None:

                    projected_net = round(
                        amount * efficiency,
                        2,
                    )

        allocations.append({
            "ad_variant_id": ad_id,
            "scope": {
                "scope_id": scope_id,
            },
            "allocation_usd": amount,
        })

        allocation_details.append({
            "ad_variant_id": ad_id,
            "scope_id": scope_id,
            "allocation_usd": amount,
            "historical_cpo_usd": ad["cpo_usd"],
            "projected_outcomes": projected_outcomes,
            "projected_net_contribution_usd":
                projected_net,
            "secondary_value":
                ad["secondary"]["value"],
            "secondary_limit_met":
                ad["secondary"]["meets_limit"],
            "objective_score": item["score"],
            "binding_constraints":
                item["candidate"][
                    "binding_constraints"
                ],
            "financial": financial,
        })

        if exclusive:
            break

    allocated_cents = sum(
        to_cents(row["allocation_usd"])
        for row in allocations
    )

    if allocated_cents + remaining_budget != budget_cents:

        raise RuntimeError(
            "Budget reconciliation failed."
        )

    if remaining_budget < 0:

        raise RuntimeError(
            "Optimizer exceeded the request budget."
        )

    if exclusive:

        if len(allocations) > 1:

            raise RuntimeError(
                "Exclusive reservation allows "
                "at most one allocation."
            )

        if allocations and allocated_cents != budget_cents:

            raise RuntimeError(
                "Exclusive reservation must use "
                "the full request budget."
            )

    strategy = (
        "Rank eligible candidates by objective "
        "efficiency and enforce request, scope, "
        "advertisement and capacity ceilings."
    )

    if exclusive:

        strategy = (
            "Compare eligible full-budget reservations "
            "using signed contribution terms, explicit "
            "incentives and whole projected outcomes. "
            "Select at most one profitable reservation "
            "or retain the entire budget."
        )

    return {
        "case_id": request["case_id"],
        "objective": objective,
        "budget_usd": from_cents(budget_cents),
        "exclusive_reservation": exclusive,
        "allocations": allocations,
        "allocated_budget_usd":
            from_cents(allocated_cents),
        "unallocated_budget_usd":
            from_cents(remaining_budget),
        "allocation_details": allocation_details,
        "excluded_candidates": excluded_candidates,
        "remaining_scope_budget_usd": {
            scope_id: from_cents(amount)
            for scope_id, amount
            in scope_remaining.items()
        },
        "requires_additional_review": any(
            row["status"] == "review_required"
            for row in excluded_candidates
        ),
        "strategy": strategy,
    }


def get_case_optimization(case_id, sample=False):

    performance = get_case_performance(
        case_id,
        sample,
    )

    return optimize_budget(performance)


def main():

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

    result = get_case_optimization(
        args.case_id,
        args.sample,
    )

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()