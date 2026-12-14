import argparse
import csv
import json
import math

from pathlib import Path

from engine.performance import get_case_performance
from engine.optimizer import optimize_budget
from engine.validator import validate_allocations


OUTPUT_COLUMNS = [
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
]


JSON_COLUMNS = [
    column
    for column in OUTPUT_COLUMNS
    if column.endswith("_json")
]


VALID_STATUSES = {
    "confirmed",
    "pending",
    "unavailable",
    "partial_window",
    "projected",
}


def clean_number(value, digits=4):

    if value is None:
        return None

    if isinstance(value, bool):
        raise ValueError("Boolean is not a metric")

    value = float(value)

    if not math.isfinite(value):
        raise ValueError("Non-finite metric")

    result = round(value, digits)

    if result.is_integer():
        return int(result)

    return result


def build_primary_metric(request, ad):

    objective = request["objective"]
    outcome = ad["outcome"]

    status = outcome["status"]

    value = None
    unit = "USD"

    if objective == "cost_per_outcome":

        value = ad.get("cpo_usd")

    elif objective == "max_confirmed_outcomes":

        unit = "count"

        if status == "confirmed":

            value = outcome.get(
                "confirmed_outcomes"
            )

    elif objective == "net_value":

        financial = ad.get("financial") or {}

        if financial.get("mode") == "exclusive_reservation":

            value = financial.get(
                "projected_net_contribution_usd"
            )

            if value is not None:
                status = "projected"

        else:

            value = financial.get(
                "historical_net_contribution_usd"
            )

    else:

        raise ValueError(
            f"Unsupported objective: {objective}"
        )

    if status not in VALID_STATUSES:

        raise ValueError(
            f"Unknown primary status: {status}"
        )

    if value is None and status == "confirmed":

        status = "unavailable"

    if status in {
        "pending",
        "unavailable",
    }:

        value = None

    return {
        "name": objective,
        "value": clean_number(value),
        "unit": unit,
        "status": status,
    }


def build_secondary_metric(request, ad):

    secondary = ad["secondary"]

    status = secondary["status"]

    value = secondary.get("value")

    meets_limit = secondary.get("meets_limit")

    if status not in VALID_STATUSES:

        raise ValueError(
            f"Unknown secondary status: {status}"
        )

    if status in {
        "pending",
        "unavailable",
    }:

        value = None
        meets_limit = None

    if value is None:

        meets_limit = None

        if status == "confirmed":
            status = "unavailable"

    return {
        "name": request.get("secondary_metric"),
        "value": clean_number(value),
        "unit": "percent",
        "status": status,
        "operator": request.get(
            "secondary_operator"
        ),
        "limit": clean_number(
            request.get("secondary_limit_pct")
        ),
        "meets_limit": meets_limit,
    }


def build_decision_metrics(performance):

    request = performance["request"]

    rows = []

    for ad in performance["advertisements"]:

        if not ad.get("client_ad"):
            continue

        if not ad.get("scope_eligible"):
            continue

        outcome = ad["outcome"]
        secondary = ad["secondary"]

        row = {
            "ad_variant_id": ad["ad_variant_id"],
            "scope": {
                "scope_id": ad["scope_id"],
            },
            "spend_usd": clean_number(
                ad["spend_usd"], 2
            ),
            "qualifying_outcomes": (
                outcome.get("confirmed_outcomes")
                if outcome["status"] == "confirmed"
                else None
            ),
            "primary": build_primary_metric(
                request,
                ad,
            ),
            "secondary": build_secondary_metric(
                request,
                ad,
            ),
        }

        if secondary.get("numerator") is not None:

            row["secondary"]["numerator"] = (
                secondary["numerator"]
            )

        if secondary.get("denominator") is not None:

            row["secondary"]["denominator"] = (
                secondary["denominator"]
            )

        if secondary.get("window_days") is not None:

            row["secondary"]["window_days"] = (
                secondary["window_days"]
            )

        rows.append(row)

    return rows


def build_evidence_refs(performance):

    request = performance["request"]

    references = {}

    def add(source_id, detail):

        if not isinstance(source_id, str) or not source_id.strip():
            return

        if not isinstance(detail, str) or not detail.strip():
            return

        if source_id not in references:
            references[source_id] = {
                "source_id": source_id,
                "detail": detail,
            }
        elif detail not in references[source_id]["detail"]:
            references[source_id]["detail"] += " " + detail


    add(
        request["case_id"],
        (
            f"Objective: {request['objective']}; "
            f"budget: ${request['budget_usd']}; "
            f"reporting cutoff: {request['as_of']}; "
            f"decision deadline: "
            f"{request['decision_deadline']}."
        ),
    )

    for ad in performance["advertisements"]:

        if not ad.get("client_ad"):
            continue

        ad_id = ad["ad_variant_id"]
        scope_id = ad["scope_id"]

        add(
            ad_id,
            (
                f"Client advertisement {ad_id}; "
                f"CTA: {ad.get('cta')}."
            ),
        )

        add(
            scope_id,
            (
                f"Placement {scope_id}; "
                f"eligible: {ad['scope_eligible']}; "
                f"spending cap: "
                f"{ad.get('scope_max_spend_usd')} USD."
            ),
        )

        for delivery_id in ad.get(
            "delivery_ids", []
        ):

            add(
                delivery_id,
                (
                    f"Historical delivery for "
                    f"{ad_id} in {scope_id}."
                ),
            )

        outcome = ad["outcome"]

        for report_id in outcome.get(
            "report_ids", []
        ):

            add(
                report_id,
                (
                    f"Outcome evidence for {ad_id} "
                    f"in {scope_id}; "
                    f"aggregate status: "
                    f"{outcome['status']}; "
                    f"aggregate confirmed subtotal: "
                    f"{outcome.get('confirmed_outcomes')}."
                ),
            )

        secondary = ad["secondary"]

        for report_id in secondary.get(
            "report_ids", []
        ):

            add(
                report_id,
                (
                    f"Secondary metric evidence for "
                    f"{ad_id} in {scope_id}; "
                    f"aggregate status: "
                    f"{secondary['status']}; "
                    f"aggregate numerator: "
                    f"{secondary.get('numerator')}; "
                    f"aggregate denominator: "
                    f"{secondary.get('denominator')}."
                ),
            )

        limit = ad.get("active_limit") or {}

        if limit.get("limit_id"):

            add(
                limit["limit_id"],
                (
                    f"Active advertisement limit "
                    f"for {ad_id} in {scope_id}; "
                    f"maximum spend: "
                    f"{limit.get('max_spend_usd')}; "
                    f"remaining capacity: "
                    f"{limit.get('remaining_capacity')}."
                ),
            )

        financial = ad.get("financial") or {}

        if financial.get("source_id"):

            add(
                financial["source_id"],
                (
                    f"Financial terms for {ad_id} in {scope_id}; "
                    f"mode: {financial.get('mode')}; "
                    f"unit contribution: "
                    f"{financial.get('unit_contribution_usd')}."
                ),
            )

    return list(references.values())


def build_baseline_rationale(
    performance,
    optimization,
):

    request = performance["request"]

    parts = []

    advertisements = {
        (ad["ad_variant_id"], ad["scope_id"]): ad
        for ad in performance["advertisements"]
    }

    for allocation in optimization[
        "allocation_details"
    ]:

        ad_id = allocation["ad_variant_id"]
        scope_id = allocation["scope_id"]
        amount = allocation["allocation_usd"]

        parts.append(
            f"Allocate ${amount:.2f} to "
            f"{ad_id} in {scope_id}."
        )

        cpo = allocation.get(
            "historical_cpo_usd"
        )

        if cpo is not None:

            parts.append(
                f"Historical cost per outcome "
                f"is ${cpo:.4f}."
            )

        secondary = allocation.get(
            "secondary_value"
        )

        if secondary is not None:

            parts.append(
                f"The secondary metric is "
                f"{secondary:.4f}% and "
                f"meets the required limit."
            )

        projected = allocation.get(
            "projected_outcomes"
        )

        if projected is not None:

            parts.append(
                f"Projected qualifying outcomes: "
                f"{projected:.4f}, assuming "
                f"historical efficiency continues."
            )

        projected_net = allocation.get(
            "projected_net_contribution_usd"
        )

        if projected_net is not None:

            parts.append(
                f"Projected net contribution: "
                f"${projected_net:.2f}."
            )

    if not optimization["allocations"]:

        parts.append(
            "No allocation satisfies the "
            "current deterministic eligibility "
            "and optimization rules."
        )

    for excluded in optimization.get(
        "excluded_candidates", []
    ):

        reasons = []

        for field in (
            "blockers",
            "review_reasons",
        ):

            values = excluded.get(field) or []

            if isinstance(values, list):

                reasons.extend(
                    str(value)
                    for value in values
                )

        if excluded.get("reason"):

            reasons.append(
                excluded["reason"]
            )

        ad = advertisements.get(
            (excluded["ad_variant_id"], excluded["scope_id"]), {}
        )
        financial = ad.get("financial") or {}

        if financial.get("mode") == "exclusive_reservation":
            projected_outcomes = financial.get("projected_whole_outcomes")
            projected_net = financial.get("projected_net_contribution_usd")

            if projected_outcomes is not None:
                reasons.append(
                    f"Projected whole qualifying outcomes: {projected_outcomes}"
                )

            if projected_net is not None:
                reasons.append(
                    f"Projected net contribution: ${projected_net:.2f}"
                )

        dates = sorted(set((ad.get("outcome") or {}).get("settlement_dates", []) + (ad.get("secondary") or {}).get("settlement_dates", [])))
        for date in dates:
            relation = "after" if date > request["decision_deadline"] else "on or before"
            reasons.append(f"Expected settlement {date}, {relation} decision deadline {request['decision_deadline']}; not confirmed at cutoff")

        if not reasons:

            reasons.append(
                excluded.get(
                    "status", "excluded"
                )
            )

        parts.append(
            f"{excluded['ad_variant_id']} "
            f"in {excluded['scope_id']}: "
            f"{'; '.join(reasons)}."
        )

    parts.append(
        f"Retain "
        f"${optimization['unallocated_budget_usd']:.2f} "
        f"unallocated."
    )

    parts.append(
        f"Decision uses evidence available "
        f"by {request['as_of']}."
    )

    return " ".join(parts)


def build_case_output(
    performance,
    enrichment=None,
):

    request = performance["request"]

    optimization = optimize_budget(
        performance
    )

    validation = validate_allocations(
        performance,
        optimization,
    )

    if not validation["valid"]:

        raise ValueError(
            f"Invalid allocation for "
            f"{request['case_id']}: "
            f"{validation['errors']}"
        )

    enrichment = enrichment or {}

    evidence = build_evidence_refs(
        performance
    )

    extra_evidence = enrichment.get(
        "evidence_refs", []
    )

    existing_refs = {row["source_id"]: row for row in evidence}

    for row in extra_evidence:
        source_id = row["source_id"]
        detail = row["detail"]

        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("Invalid enrichment source ID")
        if not isinstance(detail, str) or not detail.strip():
            raise ValueError("Invalid enrichment evidence detail")

        if source_id not in existing_refs:
            entry = {"source_id": source_id, "detail": detail}
            evidence.append(entry)
            existing_refs[source_id] = entry
        elif detail not in existing_refs[source_id]["detail"]:
            existing_refs[source_id]["detail"] += " " + detail

    return {
        "case_id": request["case_id"],
        "allocations_json":
            optimization["allocations"],
        "unallocated_budget_usd":
            optimization["unallocated_budget_usd"],
        "decision_metrics_json":
            build_decision_metrics(performance),
        "creative_recommendations_json":
            enrichment.get(
                "creative_recommendations", []
            ),
        "comparisons_json":
            enrichment.get("comparisons", []),
        "evidence_refs_json":
            evidence,
        "rationale":
            build_baseline_rationale(
                performance,
                optimization,
            ),
    }


def get_case_output(
    case_id,
    sample=False,
    enrichment=None,
):

    performance = get_case_performance(
        case_id,
        sample,
    )

    return build_case_output(
        performance,
        enrichment,
    )


def serialize_output_row(row):

    result = {}

    for column in OUTPUT_COLUMNS:

        if column not in row:

            raise ValueError(
                f"Missing output column: {column}"
            )

        value = row[column]

        if column in JSON_COLUMNS:

            if not isinstance(value, list):

                raise ValueError(
                    f"{column} must be a list"
                )

            value = json.dumps(
                value,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )

        result[column] = value

    return result


def write_output_csv(rows, output_path):

    path = Path(output_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary = path.with_name(
        path.name + ".tmp"
    )

    seen = set()

    try:

        with temporary.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as handle:

            writer = csv.DictWriter(
                handle,
                fieldnames=OUTPUT_COLUMNS,
                lineterminator="\n",
                )

            writer.writeheader()

            for row in rows:

                case_id = row["case_id"]

                if case_id in seen:

                    raise ValueError(
                        f"Duplicate case: {case_id}"
                    )

                seen.add(case_id)

                writer.writerow(
                    serialize_output_row(row)
                )

        temporary.replace(path)

    except Exception:

        temporary.unlink(missing_ok=True)

        raise

    return {
        "output_path": str(path.resolve()),
        "row_count": len(seen),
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

    parser.add_argument(
        "--output",
        default=None,
    )

    args = parser.parse_args()

    row = get_case_output(
        args.case_id,
        args.sample,
    )

    print(
        json.dumps(
            row,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )

    if args.output:

        result = write_output_csv(
            [row],
            args.output,
        )

        print("\nCSV EXPORT")

        print(
            json.dumps(
                result,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
