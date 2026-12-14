
import json

from collections import Counter

from config import CACHE_DIR
from tools.requests import get_request
from tools.briefs import get_brief_evidence
from engine.performance import get_case_performance
from engine.optimizer import optimize_budget
from engine.constraints import evaluate_case_constraints
from engine.financial import resolve_financial_terms
from engine.validator import validate_allocations


TARGET_REASONS = {
    "financial_terms_unresolved",
    "minimum_evidence_unresolved",
}


def load_audit_report():

    path = CACHE_DIR / "scored_optimizer_audit.json"

    if not path.exists():
        raise FileNotFoundError(
            "Run python -m engine.audit first."
        )

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def get_candidate_reasons(candidate):

    reasons = set(
        candidate.get("review_reasons", [])
    )

    reasons.update(
        candidate.get("blockers", [])
    )

    if candidate.get("reason"):
        reasons.add(candidate["reason"])

    return reasons


def select_cases(report):

    selected = []

    for record in report["results"]:

        reasons = set()

        if record.get("error"):
            reasons.add("execution_error")

        if (
            record.get("valid") is True
            and not record.get("allocations")
            and record["budget_usd"] > 0
        ):
            reasons.add("positive_budget_no_allocation")

        for candidate in record.get(
            "excluded_candidates", []
        ):

            candidate_reasons = get_candidate_reasons(
                candidate
            )

            reasons.update(
                candidate_reasons & TARGET_REASONS
            )

        if reasons:

            selected.append({
                "case_id": record["case_id"],
                "investigation_reasons": sorted(reasons),
            })

    return selected


def inspect_case(case_id, investigation_reasons):

    request = get_request(case_id).to_dict()

    performance = get_case_performance(case_id)

    decision = optimize_budget(performance)

    constraints = evaluate_case_constraints(
        performance
    )

    validation = validate_allocations(
        performance,
        decision,
    )

    brief = get_brief_evidence(
        request["campaign_id"]
    )

    constraint_index = {
        (
            row["ad_variant_id"],
            row["scope_id"],
        ): row
        for row in constraints["candidates"]
    }

    candidates = []

    for ad in performance["advertisements"]:

        key = (
            ad["ad_variant_id"],
            ad["scope_id"],
        )

        eligibility = constraint_index.get(
            key, {}
        )

        terms = (
            resolve_financial_terms(request, ad)
            if request["objective"] == "net_value"
            else None
        )

        candidates.append({
            "ad_variant_id": ad["ad_variant_id"],
            "scope_id": ad["scope_id"],
            "scope": ad["scope"],
            "client_ad": ad["client_ad"],
            "scope_eligible": ad["scope_eligible"],
            "ad_copy": ad["ad_copy"],
            "cta": ad["cta"],
            "media_path": ad["media_path"],
            "delivery_ids": ad["delivery_ids"],
            "historical_spend_usd": ad["spend_usd"],
            "historical_cpo_usd": ad["cpo_usd"],
            "outcome": ad["outcome"],
            "secondary": ad["secondary"],
            "financial_terms": terms,
            "financial_metrics": ad.get("financial"),
            "scope_max_spend_usd":
                ad["scope_max_spend_usd"],
            "ad_max_spend_usd":
                ad["ad_max_spend_usd"],
            "remaining_capacity":
                ad["remaining_capacity"],
            "active_limit": ad["active_limit"],
            "eligibility": eligibility,
        })

    return {
        "case_id": case_id,
        "investigation_reasons": investigation_reasons,
        "request": request,
        "campaign_brief": brief,
        "decision": decision,
        "validation": validation,
        "candidates": candidates,
        "future_ad_limits":
            performance["future_ad_limits"],
    }


def print_case_summary(result):

    request = result["request"]
    decision = result["decision"]

    print("\n" + "=" * 75)

    print("CASE:", result["case_id"])

    print(
        "Investigation:",
        ", ".join(result["investigation_reasons"]),
    )

    print("Objective:", request["objective"])
    print("Budget:", request["budget_usd"])
    print("As of:", request["as_of"])
    print("Deadline:", request["decision_deadline"])

    print("\nQUESTION:")
    print(request["question"])

    print("\nALLOCATIONS:")

    print(
        json.dumps(
            decision["allocations"],
            indent=2,
            ensure_ascii=False,
        )
    )

    print(
        "Unallocated:",
        decision["unallocated_budget_usd"],
    )

    print("\nCANDIDATES:")

    for candidate in result["candidates"]:

        eligibility = candidate["eligibility"]

        print(
            f"\n{candidate['ad_variant_id']} | "
            f"{candidate['scope_id']}"
        )

        print(
            "Status:",
            eligibility.get("status"),
        )

        print(
            "Blockers:",
            eligibility.get("blockers", []),
        )

        print(
            "Review reasons:",
            eligibility.get("review_reasons", []),
        )

        print(
            "Outcome status:",
            candidate["outcome"]["status"],
        )

        print(
            "Confirmed outcomes:",
            candidate["outcome"]["confirmed_outcomes"],
        )

        print(
            "Secondary status:",
            candidate["secondary"]["status"],
        )

        print(
            "Secondary value:",
            candidate["secondary"]["value"],
        )

        print(
            "Financial terms:",
            candidate["financial_terms"],
        )

        print(
            "Financial metrics:",
            candidate["financial_metrics"],
        )

        print(
            "Maximum allocation:",
            eligibility.get("max_allocation_usd"),
        )

        active_limit = candidate["active_limit"]

        if active_limit:

            print(
                "Limit reason:",
                active_limit.get("reason"),
            )

    print(
        "\nVALIDATION:",
        result["validation"]["valid"],
    )


def main():

    report = load_audit_report()

    selected = select_cases(report)

    results = []
    errors = []
    counts = Counter()

    print("OPTIMIZER DIAGNOSTIC INVESTIGATION")

    print(
        "Unique cases selected:",
        len(selected),
    )

    for item in selected:

        case_id = item["case_id"]

        try:

            result = inspect_case(
                case_id,
                item["investigation_reasons"],
            )

            results.append(result)

            counts["inspected_cases"] += 1

            for reason in item["investigation_reasons"]:
                counts[reason] += 1

            print_case_summary(result)

        except Exception as exc:

            errors.append({
                "case_id": case_id,
                "error_type": type(exc).__name__,
                "message": str(exc),
            })

            print(
                f"Inspection failed for {case_id}: "
                f"{type(exc).__name__}: {exc}"
            )

    summary = {
        "selected_cases": len(selected),
        "inspected_cases": len(results),
        "inspection_errors": len(errors),
        "case_level_counts": dict(counts),
        "no_allocation_case_ids": [
            result["case_id"]
            for result in results
            if not result["decision"]["allocations"]
            and result["request"]["budget_usd"] > 0
        ],
    }

    output = {
        "summary": summary,
        "results": results,
        "errors": errors,
    }

    CACHE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    path = CACHE_DIR / "optimizer_diagnostics.json"

    path.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False,
            default=str,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 75)

    print("DIAGNOSTIC SUMMARY")

    print(
        json.dumps(
            summary,
            indent=2,
        )
    )

    print(f"\nReport saved: {path}")

    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
