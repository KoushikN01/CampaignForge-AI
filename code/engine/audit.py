
import csv
import json
import time

from collections import Counter
from decimal import Decimal

from config import DATASET_DIR, CACHE_DIR
from tools.requests import load_requests

from engine.performance import get_case_performance
from engine.optimizer import optimize_budget
from engine.validator import validate_allocations


def normalize_allocations(allocations):

    result = {}

    for row in allocations:

        key = (
            row["ad_variant_id"],
            row["scope"]["scope_id"],
        )

        amount = Decimal(
            str(row["allocation_usd"])
        )

        result[key] = (
            result.get(key, Decimal("0"))
            + amount
        )

    return result


def load_sample_references():

    path = DATASET_DIR / "sample_output.csv"

    references = {}

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        for row in csv.DictReader(file):

            references[row["case_id"]] = {
                "allocations": json.loads(
                    row["allocations_json"]
                ),
                "unallocated_budget_usd": Decimal(
                    row["unallocated_budget_usd"]
                ),
            }

    return references


def compare_sample(decision, reference):

    actual = normalize_allocations(
        decision["allocations"]
    )

    expected = normalize_allocations(
        reference["allocations"]
    )

    actual_unallocated = Decimal(
        str(decision["unallocated_budget_usd"])
    )

    expected_unallocated = reference[
        "unallocated_budget_usd"
    ]

    return (
        actual == expected
        and actual_unallocated == expected_unallocated
    )


def audit_requests(sample=False):

    requests = load_requests(sample)

    references = (
        load_sample_references()
        if sample
        else {}
    )

    counters = Counter()
    objective_counts = Counter()
    review_reasons = Counter()

    results = []
    started = time.perf_counter()

    for index, request in enumerate(
        requests,
        start=1,
    ):

        case_id = request.case_id

        counters["total"] += 1

        objective_counts[request.objective] += 1

        record = {
            "case_id": case_id,
            "objective": request.objective,
            "budget_usd": request.budget_usd,
        }

        try:

            performance = get_case_performance(
                case_id,
                sample,
            )

            decision = optimize_budget(
                performance
            )

            validation = validate_allocations(
                performance,
                decision,
            )

            record.update({
                "valid": validation["valid"],
                "allocations":
                    decision["allocations"],
                "allocated_budget_usd":
                    decision["allocated_budget_usd"],
                "unallocated_budget_usd":
                    decision["unallocated_budget_usd"],
                "requires_additional_review":
                    decision[
                        "requires_additional_review"
                    ],
                "validation_errors":
                    validation["errors"],
                "excluded_candidates":
                    decision["excluded_candidates"],
            })

            if validation["valid"]:

                counters["valid"] += 1

            else:

                counters["invalid"] += 1

            if decision["allocations"]:

                counters["has_allocations"] += 1

            else:

                counters["no_allocations"] += 1

                if request.budget_usd > 0:

                    counters[
                        "positive_budget_no_allocation"
                    ] += 1

            if decision["requires_additional_review"]:

                counters["review_required"] += 1

            for candidate in decision[
                "excluded_candidates"
            ]:

                for reason in candidate.get(
                    "review_reasons",
                    [],
                ):

                    review_reasons[reason] += 1

                if candidate.get("reason"):

                    review_reasons[
                        candidate["reason"]
                    ] += 1

            if sample:

                reference = references.get(
                    case_id
                )

                if reference is None:

                    counters[
                        "missing_reference"
                    ] += 1

                else:

                    matched = compare_sample(
                        decision,
                        reference,
                    )

                    record["reference_match"] = (
                        matched
                    )

                    if matched:

                        counters[
                            "exact_allocation_match"
                        ] += 1

                    else:

                        counters[
                            "allocation_mismatch"
                        ] += 1

                        record[
                            "reference_allocations"
                        ] = reference["allocations"]

                        record[
                            "reference_unallocated"
                        ] = float(
                            reference[
                                "unallocated_budget_usd"
                            ]
                        )

        except Exception as exc:

            counters["execution_errors"] += 1

            record["error"] = {
                "type": type(exc).__name__,
                "message": str(exc),
            }

        results.append(record)

        if index % 50 == 0:

            print(
                f"Processed {index}/{len(requests)}"
            )

    elapsed = time.perf_counter() - started

    summary = {
        "dataset": (
            "sample" if sample else "scored"
        ),
        "counts": dict(counters),
        "objectives": dict(objective_counts),
        "review_reasons": dict(
            review_reasons.most_common()
        ),
        "execution_seconds": round(
            elapsed,
            4,
        ),
    }

    if sample:

        summary["mismatched_case_ids"] = [
            row["case_id"]

            for row in results

            if row.get("reference_match") is False
        ]

        summary["exact_allocation_match_pct"] = (
            round(
                counters["exact_allocation_match"]
                / len(requests) * 100,
                2,
            )
            if requests
            else None
        )

    return {
        "summary": summary,
        "results": results,
    }


def main():

    CACHE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    for sample in [True, False]:

        print(
            "\nAUDITING "
            + ("SAMPLE" if sample else "SCORED")
            + " REQUESTS"
        )

        report = audit_requests(sample)

        filename = (
            "sample_optimizer_audit.json"
            if sample
            else "scored_optimizer_audit.json"
        )

        path = CACHE_DIR / filename

        path.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )

        print(
            json.dumps(
                report["summary"],
                indent=2,
                ensure_ascii=False,
            )
        )

        print(f"Report saved: {path}")


if __name__ == "__main__":
    main()
