
import math
import operator


def safe_divide(
    numerator: float | None,
    denominator: float | None,
) -> float | None:

    if numerator is None or denominator is None:
        return None

    if not math.isfinite(numerator):
        return None

    if not math.isfinite(denominator):
        return None

    if denominator <= 0:
        return None

    return numerator / denominator


def percentage(
    numerator: float | None,
    denominator: float | None,
) -> float | None:

    result = safe_divide(
        numerator,
        denominator,
    )

    if result is None:
        return None

    return result * 100


def calculate_ctr(
    clicks: int | None,
    impressions: int | None,
) -> float | None:

    return percentage(clicks, impressions)


def calculate_cpc(
    spend: float | None,
    clicks: int | None,
) -> float | None:

    return safe_divide(spend, clicks)


def calculate_cpm(
    spend: float | None,
    impressions: int | None,
) -> float | None:

    result = safe_divide(spend, impressions)

    if result is None:
        return None

    return result * 1000


def calculate_cpo(
    spend: float | None,
    outcomes: int | None,
) -> float | None:

    return safe_divide(spend, outcomes)


def calculate_conversion_rate(
    outcomes: int | None,
    clicks: int | None,
) -> float | None:

    return percentage(outcomes, clicks)


def calculate_secondary_rate(
    numerator: int | None,
    denominator: int | None,
) -> float | None:

    if numerator is None or denominator is None:
        return None

    if numerator < 0 or numerator > denominator:
        return None

    return percentage(numerator, denominator)


def meets_secondary_limit(
    value: float | None,
    comparison_operator: str,
    limit: float | None,
) -> bool | None:

    if value is None or limit is None:
        return None

    operators = {
        "<=": operator.le,
        ">=": operator.ge,
        "<": operator.lt,
        ">": operator.gt,
        "=": operator.eq,
        "==": operator.eq,
    }

    if comparison_operator not in operators:
        raise ValueError(
            f"Unsupported operator: {comparison_operator}"
        )

    if not math.isfinite(value) or not math.isfinite(limit):
        return None

    equal = math.isclose(
        value,
        limit,
        rel_tol=1e-12,
        abs_tol=1e-12,
    )

    if comparison_operator in ("=", "=="):
        return equal

    if equal:
        return comparison_operator in ("<=", ">=")

    return operators[comparison_operator](
        value, limit
    )


def calculate_net_contribution(
    outcomes: int | None,
    spend: float | None,
    outcome_value: float | None,
    incentive_cost: float | None,
) -> float | None:

    values = (
        outcomes,
        spend,
        outcome_value,
        incentive_cost,
    )

    if any(value is None for value in values):
        return None

    if not all(math.isfinite(value) for value in values):
        return None

    return (
        outcomes * (outcome_value - incentive_cost)
        - spend
    )


def calculate_signed_net_contribution(
    outcomes: int | None,
    spend: float | None,
    signed_unit_contribution: float | None,
) -> float | None:

    values = (
        outcomes,
        spend,
        signed_unit_contribution,
    )

    if any(value is None for value in values):
        return None

    if not all(math.isfinite(value) for value in values):
        return None

    return (
        outcomes * signed_unit_contribution
        - spend
    )


def calculate_video_retention(
    playbacks_at_start: int | None,
    playbacks_at_end: int | None,
) -> float | None:

    if playbacks_at_start is None:
        return None

    if playbacks_at_end is None:
        return None

    if not 0 <= playbacks_at_end <= playbacks_at_start:
        return None

    return percentage(
        playbacks_at_end,
        playbacks_at_start,
    )


def calculate_video_dropoff(
    playbacks_at_start: int | None,
    playbacks_at_end: int | None,
) -> float | None:

    retention = calculate_video_retention(
        playbacks_at_start,
        playbacks_at_end,
    )

    if retention is None:
        return None

    return 100 - retention


def project_outcomes(
    allocation_usd: float | None,
    historical_cpo: float | None,
) -> float | None:

    if allocation_usd is None:
        return None

    if allocation_usd < 0:
        return None

    return safe_divide(
        allocation_usd,
        historical_cpo,
    )


def round_metric(
    value: float | None,
    digits: int = 4,
) -> float | None:

    if value is None:
        return None

    if not math.isfinite(value):
        return None

    return round(value, digits)


if __name__ == "__main__":
    import json

    results = {
        "ctr_pct": calculate_ctr(120, 4000),
        "cpc_usd": calculate_cpc(72, 120),
        "cpm_usd": calculate_cpm(72, 4000),
        "cpo_usd": calculate_cpo(72, 12),
        "conversion_rate_pct":
            calculate_conversion_rate(12, 120),

        "secondary_rate_pct":
            calculate_secondary_rate(3, 25),

        "secondary_limit_met":
            meets_secondary_limit(12, "<=", 10),

        "net_contribution_usd":
            calculate_net_contribution(
                10, 100, 25, 5
            ),

        "signed_net_contribution_usd":
            calculate_signed_net_contribution(
                10, 100, 22
            ),

        "video_retention_pct":
            calculate_video_retention(1180, 690),

        "video_dropoff_pct":
            calculate_video_dropoff(1180, 690),

        "projected_outcomes":
            project_outcomes(110, 6),

        "zero_outcome_cpo":
            calculate_cpo(100, 0),

        "missing_outcome_cpo":
            calculate_cpo(100, None),

        "confirmed_zero_secondary":
            calculate_secondary_rate(0, 25),

        "pending_secondary":
            calculate_secondary_rate(None, 25),
    }

    print(json.dumps(
        results,
        indent=2,
        allow_nan=False,
    ))

    print("Metric calculations completed successfully")
