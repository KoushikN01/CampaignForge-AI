import argparse
import json

from collections import defaultdict
from decimal import Decimal, InvalidOperation

from engine.financial import is_exclusive_reservation
from engine.performance import get_case_performance
from engine.constraints import evaluate_case_constraints
from engine.optimizer import get_case_optimization


def money(value):

    if isinstance(value, bool):
        raise ValueError("Boolean is not a monetary amount")

    try:

        amount = Decimal(str(value))

        if not amount.is_finite() or amount < 0:
            raise ValueError("Invalid monetary amount")

        if amount != amount.quantize(Decimal("0.01")):
            raise ValueError(
                "Monetary amount exceeds two decimal places"
            )

    except (InvalidOperation, TypeError):
        raise ValueError("Invalid monetary amount")

    return amount


def validate_allocations(performance, decision):

    request = performance["request"]

    errors = []

    budget = money(request["budget_usd"])

    exclusive = is_exclusive_reservation(request)

    constraints = evaluate_case_constraints(
        performance
    )

    candidates = {
        (
            row["scope_id"],
            row["ad_variant_id"],
        ): row
        for row in constraints["candidates"]
    }

    advertisements = {
        (
            row["scope_id"],
            row["ad_variant_id"],
        ): row
        for row in performance["advertisements"]
    }

    scope_caps = {}

    for ad in performance["advertisements"]:

        scope_id = ad["scope_id"]

        cap = ad.get("scope_max_spend_usd")

        if cap is not None:

            cap = Decimal(str(cap))

            if scope_id in scope_caps:

                scope_caps[scope_id] = min(
                    scope_caps[scope_id],
                    cap,
                )

            else:

                scope_caps[scope_id] = cap

    allocated = Decimal("0")

    scope_totals = defaultdict(
        lambda: Decimal("0")
    )

    seen = set()

    allocations = decision.get("allocations")

    if not isinstance(allocations, list):

        return {
            "case_id": request["case_id"],
            "valid": False,
            "errors": ["Allocations must be a list"],
        }

    for index, row in enumerate(allocations):

        try:

            if not isinstance(row, dict):
                raise ValueError(
                    "Allocation must be an object"
                )

            ad_id = row["ad_variant_id"]

            scope_id = row["scope"]["scope_id"]

            if not isinstance(ad_id, str) or not ad_id.strip():
                raise ValueError(
                    "Invalid advertisement ID"
                )

            if not isinstance(scope_id, str) or not scope_id.strip():
                raise ValueError(
                    "Invalid scope ID"
                )

            amount = money(
                row["allocation_usd"]
            )

        except (
            KeyError,
            TypeError,
            ValueError,
            InvalidOperation,
        ) as exc:

            errors.append(
                f"Invalid allocation {index}: {exc}"
            )

            continue

        key = (scope_id, ad_id)

        allocated += amount

        scope_totals[scope_id] += amount

        if key in seen:

            errors.append(
                f"Duplicate allocation: {key}"
            )

        seen.add(key)

        if amount <= 0:

            errors.append(
                f"Allocation must be positive: {key}"
            )

        ad = advertisements.get(key)

        candidate = candidates.get(key)

        if ad is None or candidate is None:

            errors.append(
                f"Unknown advertisement or scope: {key}"
            )

            continue

        if not ad["client_ad"]:

            errors.append(
                f"Non-client advertisement: {key}"
            )

        if not ad["scope_eligible"]:

            errors.append(
                f"Ineligible scope: {key}"
            )

        if candidate["status"] != "eligible":

            errors.append(
                f"Candidate not eligible: {key}"
            )

        ceiling = candidate.get(
            "max_allocation_usd"
        )

        if ceiling is None:

            errors.append(
                f"Unresolved spending ceiling: {key}"
            )

        elif amount > Decimal(str(ceiling)):

            errors.append(
                f"Advertisement ceiling exceeded: {key}"
            )

        if exclusive:

            financial = ad.get("financial") or {}

            if financial.get("mode") != "exclusive_reservation":

                errors.append(
                    f"Unresolved reservation terms: {key}"
                )

            else:

                projected_net = financial.get(
                    "projected_net_contribution_usd"
                )

                reservation_price = financial.get(
                    "reservation_price_usd"
                )

                if projected_net is None or projected_net <= 0:

                    errors.append(
                        f"Reservation does not offer "
                        f"positive projected net value: {key}"
                    )

                if reservation_price is None:

                    errors.append(
                        f"Missing reservation price: {key}"
                    )

                else:

                    try:

                        price = money(reservation_price)

                        if amount != price:

                            errors.append(
                                f"Allocation does not match "
                                f"reservation price: {key}"
                            )

                        if price != budget:

                            errors.append(
                                f"Reservation price does not "
                                f"match request budget: {key}"
                            )

                    except ValueError:

                        errors.append(
                            f"Invalid reservation price: {key}"
                        )

    for scope_id, amount in scope_totals.items():

        cap = scope_caps.get(scope_id)

        if cap is not None and amount > cap:

            errors.append(
                f"Shared scope ceiling exceeded: "
                f"{scope_id}"
            )

    if allocated > budget:

        errors.append(
            "Total allocation exceeds request budget"
        )

    try:

        unallocated = money(
            decision["unallocated_budget_usd"]
        )

        if allocated + unallocated != budget:

            errors.append(
                "Budget reconciliation failed"
            )

    except (
        KeyError,
        TypeError,
        ValueError,
        InvalidOperation,
    ):

        unallocated = None

        errors.append(
            "Invalid unallocated budget"
        )

    if exclusive:

        if len(allocations) > 1:

            errors.append(
                "Exclusive reservation permits "
                "at most one allocation"
            )

        if allocations and allocated != budget:

            errors.append(
                "Exclusive reservation requires "
                "full-budget allocation"
            )

        if not allocations and unallocated != budget:

            errors.append(
                "Without a reservation, the full "
                "budget must remain unallocated"
            )

    return {
        "case_id": request["case_id"],
        "valid": not errors,
        "budget_usd": float(budget),
        "allocated_budget_usd": float(allocated),
        "unallocated_budget_usd": (
            float(unallocated)
            if unallocated is not None
            else None
        ),
        "allocation_count": len(allocations),
        "exclusive_reservation": exclusive,
        "errors": errors,
    }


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

    performance = get_case_performance(
        args.case_id,
        args.sample,
    )

    decision = get_case_optimization(
        args.case_id,
        args.sample,
    )

    result = validate_allocations(
        performance,
        decision,
    )

    print(
        json.dumps(
            result,
            indent=2,
            allow_nan=False,
        )
    )

    if not result["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()