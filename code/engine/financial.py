import re

from decimal import Decimal, ROUND_FLOOR


def is_exclusive_reservation(request):
    return (
        "full-budget alternatives"
        in request["question"].lower()
    )


def resolve_financial_terms(request, ad):

    question = request["question"]
    cutoff = request["as_of"]
    ad_id = ad["ad_variant_id"]

    if is_exclusive_reservation(request):

        limit = ad.get("active_limit") or {}

        reason = limit.get("reason", "")

        if not limit.get("reported_on"):
            return None

        if not limit.get("effective_on"):
            return None

        if limit["reported_on"] > cutoff:
            return None

        if limit["effective_on"] > cutoff:
            return None

        if limit.get("ad_id") != ad_id:
            return None

        if limit.get("scope_id") != ad["scope_id"]:
            return None

        match = re.search(
            r"Signed account finance terms for this full "
            r"\$([\d.]+) booking\.\s*"
            r"Contribution is \$([\d.]+) "
            r"per qualifying order",
            reason,
            re.IGNORECASE,
        )

        if not match:
            return None

        if "before the per-order incentive" not in reason:
            return None

        incentive = request.get("incentive_cost_usd")

        if incentive is None:
            return None

        price = float(match.group(1))
        contribution = float(match.group(2))

        if price != request["budget_usd"]:
            return None

        return {
            "mode": "exclusive_reservation",
            "unit_value_usd": contribution,
            "incentive_cost_usd": incentive,
            "unit_contribution_usd": float(
                Decimal(str(contribution))
                - Decimal(str(incentive))
            ),
            "reservation_price_usd": price,
            "source_id": limit["limit_id"],
            "source_text": reason,
        }

    if "signed contribution terms" in question.lower():

        date_match = re.search(
            r"published and effective on "
            r"(\d{4}-\d{2}-\d{2})",
            question,
            re.IGNORECASE,
        )

        if not date_match:
            return None

        if date_match.group(1) > cutoff:
            return None

        if "already reflect returns and offer credits" not in question:
            return None

        terms = re.findall(
            r"\$([\d.]+)\s*"
            r"(?:per qualifying unit\s*)?"
            r"for\s+(ad_\d+)",
            question,
            re.IGNORECASE,
        )

        matching = [
            float(value)
            for value, identifier in terms
            if identifier == ad_id
        ]

        if len(matching) != 1:
            return None

        return {
            "mode": "signed_unit_contribution",
            "unit_value_usd": matching[0],
            "incentive_cost_usd": None,
            "unit_contribution_usd": matching[0],
            "source_id": request["case_id"],
            "effective_on": date_match.group(1),
            "adjustments_already_included": True,
        }

    value = request.get("outcome_value_usd")

    if value is None:
        return None

    incentive = request.get("incentive_cost_usd")

    deduction = (
        incentive if incentive is not None else 0
    )

    return {
        "mode": "standard",
        "unit_value_usd": value,
        "incentive_cost_usd": incentive,
        "unit_contribution_usd": float(
            Decimal(str(value))
            - Decimal(str(deduction))
        ),
        "source_id": request["case_id"],
        "incentive_treatment": (
            "explicit_deduction"
            if incentive is not None
            else "no_separate_incentive_specified"
        ),
    }


def calculate_financial_metrics(request, ad):

    terms = resolve_financial_terms(request, ad)

    if terms is None:
        return None

    outcome = ad["outcome"]

    if outcome["status"] != "confirmed":
        return None

    outcomes = outcome["confirmed_outcomes"]
    spend = ad["spend_usd"]

    if outcomes is None or spend <= 0:
        return None

    quantity = Decimal(str(outcomes))
    cost = Decimal(str(spend))

    unit = Decimal(
        str(terms["unit_contribution_usd"])
    )

    historical_net = quantity * unit - cost

    result = {
        **terms,
        "historical_net_contribution_usd": None,
        "net_contribution_per_dollar": None,
        "one_order_reversal_impact_usd": None,
        "net_after_one_reversal_usd": None,
    }

    if terms["mode"] != "exclusive_reservation":

        result.update({
            "historical_net_contribution_usd":
                float(historical_net),

            "net_contribution_per_dollar":
                float(historical_net / cost),

            "one_order_reversal_impact_usd":
                float(-unit) if outcomes >= 1 else None,

            "net_after_one_reversal_usd":
                float(historical_net - unit)
                if outcomes >= 1 else None,
        })

    else:

        price = Decimal(
            str(terms["reservation_price_usd"])
        )

        projected = (
            price * quantity / cost
        ).to_integral_value(
            rounding=ROUND_FLOOR
        )

        projected_net = projected * unit - price

        result.update({
            "projected_whole_outcomes":
                int(projected),

            "projected_net_contribution_usd":
                float(projected_net),

            "projected_net_per_dollar":
                float(projected_net / price),

            "profitable_reservation":
                projected_net > 0,
        })

    return result


def enrich_financial_metrics(request, advertisements):

    if request["objective"] != "net_value":
        return advertisements

    for ad in advertisements:

        financial = calculate_financial_metrics(
            request,
            ad,
        )

        ad["financial"] = financial

        ad["net_contribution_usd"] = (
            financial["historical_net_contribution_usd"]
            if financial is not None
            else None
        )

    return advertisements