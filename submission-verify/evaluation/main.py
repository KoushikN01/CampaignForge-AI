
import argparse
import csv
import json
import math
import sys

from collections import Counter
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE_DIR))

from config import ROOT_DIR, DATASET_DIR
from tools.requests import load_requests
from tools.evidence import get_resolved_evidence
from engine.performance import get_case_performance
from engine.validator import validate_allocations
from engine.output_builder import OUTPUT_COLUMNS, JSON_COLUMNS


VALID_STATUSES = {
    "confirmed",
    "pending",
    "unavailable",
    "partial_window",
    "projected",
}


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def close_number(actual, expected, tolerance=0.0001):
    if expected is None:
        return actual is None

    if isinstance(actual, bool):
        return False

    if not isinstance(actual, (int, float)):
        return False

    return math.isfinite(actual) and math.isclose(
        actual,
        expected,
        rel_tol=0,
        abs_tol=tolerance,
    )


def placement_key(row):
    return (
        row["ad_variant_id"],
        row["scope"]["scope_id"],
    )


def parse_row(row):
    if set(row) != set(OUTPUT_COLUMNS):
        raise ValueError("Invalid CSV columns")

    parsed = dict(row)

    for column in JSON_COLUMNS:
        value = json.loads(
            row[column],
            parse_constant=reject_constant,
        )

        if not isinstance(value, list):
            raise ValueError(f"{column} is not an array")

        if not all(isinstance(x, dict) for x in value):
            raise ValueError(f"{column} contains non-object items")

        parsed[column] = value

    if not row["rationale"].strip():
        raise ValueError("Missing rationale")

    return parsed


def collect_source_ids(value, result):
    id_fields = {
        "case_id",
        "campaign_id",
        "scope_id",
        "ad_id",
        "ad_variant_id",
        "delivery_id",
        "report_id",
        "limit_id",
        "comparison_id",
        "arm_id",
        "segment_report_id",
        "source_id",
        "source_path",
        "relative_path",
        "media_path",
    }

    if isinstance(value, dict):
        for key, item in value.items():
            if key in id_fields and isinstance(item, str):
                result.add(item)

                if key == "media_path":
                    for path in item.splitlines():
                        result.add(path.strip())

            collect_source_ids(item, result)

    elif isinstance(value, list):
        for item in value:
            collect_source_ids(item, result)


def expected_primary(request, ad):
    status = ad["outcome"]["status"]
    objective = request["objective"]
    value = None
    unit = "USD"

    if objective == "cost_per_outcome":
        value = ad["cpo_usd"]

    elif objective == "max_confirmed_outcomes":
        unit = "count"

        if status == "confirmed":
            value = ad["outcome"]["confirmed_outcomes"]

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

    if value is None and status == "confirmed":
        status = "unavailable"

    if status in {"pending", "unavailable"}:
        value = None

    return {
        "name": objective,
        "value": value,
        "unit": unit,
        "status": status,
    }


def check_metric(actual, expected, label, errors):
    if not isinstance(actual, dict):
        errors.append(f"{label}: invalid metric object")
        return

    for field in ("name", "unit", "status"):
        if field not in actual:
            errors.append(f"{label}: missing {field}")

        elif actual[field] != expected[field]:
            errors.append(f"{label}: incorrect {field}")

    if actual.get("status") not in VALID_STATUSES:
        errors.append(f"{label}: invalid status")

    if "value" not in actual:
        errors.append(f"{label}: missing value")

    elif not close_number(
        actual["value"],
        expected["value"],
    ):
        errors.append(
            f"{label}: incorrect value; "
            f"expected {expected['value']}, "
            f"received {actual['value']}"
        )


def check_decision_metrics(row, performance, errors):
    request = performance["request"]

    candidates = {
        (ad["ad_variant_id"], ad["scope_id"]): ad
        for ad in performance["advertisements"]
        if ad["client_ad"] and ad["scope_eligible"]
    }

    seen = set()

    for metric in row["decision_metrics_json"]:
        key = placement_key(metric)

        if key in seen:
            errors.append(f"Duplicate metric: {key}")

        seen.add(key)

        ad = candidates.get(key)

        if ad is None:
            errors.append(f"Invalid metric placement: {key}")
            continue

        check_metric(
            metric.get("primary"),
            expected_primary(request, ad),
            f"{key} primary",
            errors,
        )

        secondary = ad["secondary"]
        status = secondary["status"]
        value = secondary.get("value")
        meets = secondary.get("meets_limit")

        if status in {"pending", "unavailable"}:
            value = None
            meets = None

        if value is None:
            meets = None

            if status == "confirmed":
                status = "unavailable"

        expected = {
            "name": request["secondary_metric"],
            "unit": "percent",
            "status": status,
            "value": value,
        }

        actual = metric.get("secondary")

        check_metric(
            actual,
            expected,
            f"{key} secondary",
            errors,
        )

        if not isinstance(actual, dict):
            continue

        if actual.get("operator") != request["secondary_operator"]:
            errors.append(f"{key}: incorrect secondary operator")

        if not close_number(
            actual.get("limit"),
            request["secondary_limit_pct"],
        ):
            errors.append(f"{key}: incorrect secondary limit")

        if "meets_limit" not in actual:
            errors.append(f"{key}: missing meets_limit")

        elif actual["meets_limit"] is not meets:
            errors.append(f"{key}: incorrect secondary verdict")

        if "spend_usd" in metric:
            if not close_number(
                metric["spend_usd"],
                ad["spend_usd"],
                tolerance=0.0051,
            ):
                errors.append(f"{key}: incorrect historical spend")

        if "qualifying_outcomes" in metric:
            count = (
                ad["outcome"]["confirmed_outcomes"]
                if ad["outcome"]["status"] == "confirmed"
                else None
            )

            if not close_number(
                metric["qualifying_outcomes"],
                count,
            ):
                errors.append(f"{key}: incorrect outcome count")

    missing = set(candidates) - seen

    if missing:
        errors.append(
            f"Missing decision metrics: {sorted(missing)}"
        )


def check_comparisons(row, evidence, errors, warnings):
    recorded = {
        item["comparison_id"]: item
        for item in evidence["comparisons"]
    }

    for comparison in row["comparisons_json"]:
        status = comparison.get("status")

        for field in ("arms", "varied", "held_fixed"):
            values = comparison.get(field)

            if not isinstance(values, list) or not all(
                isinstance(x, str) for x in values
            ):
                errors.append(
                    f"Comparison has invalid {field}"
                )

        arms = comparison.get("arms", [])

        if not isinstance(arms, list) or not all(
            isinstance(x, str) for x in arms
        ):
            continue

        if len(set(arms)) < 2:
            errors.append("Comparison needs distinct arms")

        if status == "analyzed":
            cid = comparison.get("comparison_id")

            if cid not in recorded:
                errors.append(f"Unknown comparison: {cid}")

            if not comparison.get("finding"):
                errors.append("Missing comparison finding")

            warnings.append(
                "Review historical comparison findings, "
                "arm metrics and causal interpretation."
            )

        elif status == "proposed":
            if comparison.get("comparison_id") is not None:
                errors.append("Proposed comparison has recorded ID")

            if not comparison.get("decision_rule"):
                errors.append("Missing experiment decision rule")

            cost = comparison.get("estimated_cost_usd")
            available = comparison.get("available_for_test_usd")

            if cost is not None and available is not None:
                if not all(
                    isinstance(x, (int, float))
                    and not isinstance(x, bool)
                    and math.isfinite(x)
                    and x >= 0
                    for x in (cost, available)
                ):
                    errors.append("Invalid experiment cost")

                else:
                    remaining = float(
                        row["unallocated_budget_usd"]
                    )

                    if not close_number(
                        available, remaining, 0.0051
                    ):
                        errors.append("Incorrect experiment budget")

                    if comparison.get("fits_budget") is not (
                        cost <= available
                    ):
                        errors.append(
                            "Incorrect experiment budget verdict"
                        )

            warnings.append(
                "Review experiment prices, sample size, "
                "delivery timing and reporting deadline."
            )

        else:
            errors.append("Invalid comparison status")


def evaluate_case(raw_row, request, sample=False):
    errors = []
    warnings = []
    steps = []

    case_id = request.case_id

    try:
        row = parse_row(raw_row)
        steps.append("Parsed required CSV and JSON fields")

        evidence = get_resolved_evidence(
            case_id,
            sample=sample,
        )

        performance = get_case_performance(
            case_id,
            sample=sample,
        )

        steps.append(
            f"Retrieved evidence using cutoff {request.as_of}"
        )

        allocation_check = validate_allocations(
            performance,
            {
                "allocations": row["allocations_json"],
                "unallocated_budget_usd":
                    row["unallocated_budget_usd"],
            },
        )

        errors.extend(allocation_check["errors"])

        steps.append(
            "Checked eligibility, capacity, spending limits "
            "and budget reconciliation"
        )

        check_decision_metrics(
            row,
            performance,
            errors,
        )

        steps.append(
            "Compared submitted metrics with reconstructed "
            "historical and financial metrics"
        )

        known_ids = {case_id, request.campaign_id}

        collect_source_ids(evidence, known_ids)

        for reference in row["evidence_refs_json"]:
            source = reference.get("source_id")
            detail = reference.get("detail")

            if not isinstance(source, str) or not source:
                errors.append("Invalid evidence source ID")
                continue

            if source not in known_ids:
                warnings.append(
                    f"Evidence source requires verification: {source}"
                )

            if not isinstance(detail, str) or not detail.strip():
                errors.append(f"Missing evidence detail: {source}")

        if not row["evidence_refs_json"]:
            errors.append("No evidence references")

        check_comparisons(
            row,
            evidence,
            errors,
            warnings,
        )

        for creative in row["creative_recommendations_json"]:
            ad_id = creative.get("ad_variant_id")

            if ad_id is not None and ad_id not in known_ids:
                errors.append(f"Unknown creative ad: {ad_id}")

            for field in (
                "element",
                "proposed_change",
                "reference",
            ):
                if not isinstance(
                    creative.get(field), str
                ) or not creative[field].strip():
                    errors.append(
                        f"Creative recommendation missing {field}"
                    )

            warnings.append(
                "Verify creative observations against actual "
                "media and execution traces."
            )

        warnings.append(
            "Objective optimality and free-text factual "
            "completeness are not independently established."
        )

    except Exception as exc:
        errors.append(
            f"{type(exc).__name__}: {exc}"
        )

    verdict = (
        "FAIL" if errors
        else "REVIEW_REQUIRED" if warnings
        else "PASS"
    )

    return {
        "case_id": case_id,
        "verdict": verdict,
        "steps": steps,
        "errors": errors,
        "warnings": list(dict.fromkeys(warnings)),
    }


def write_report(results, path, coverage_errors):
    counts = Counter(x["verdict"] for x in results)

    lines = [
        "# CampaignForge AI — Evaluation Report",
        "",
        "Local evaluator results, not official HackerRank scores.",
        "",
        f"- Cases evaluated: {len(results)}",
        f"- PASS: {counts['PASS']}",
        f"- FAIL: {counts['FAIL']}",
        f"- REVIEW_REQUIRED: {counts['REVIEW_REQUIRED']}",
        "",
        "## Evaluation limitations",
        "",
        "Allocation validation shares the solution's evidence "
        "and constraint engine. This report does not establish "
        "independent objective optimality or semantic correctness.",
        "",
    ]

    for error in coverage_errors:
        lines.append(f"- Coverage error: {error}")

    for result in results:
        lines.extend([
            "",
            f"## {result['case_id']} — {result['verdict']}",
            "",
            "Checks performed:",
        ])

        for step in result["steps"]:
            lines.append(f"- {step}")

        for error in result["errors"]:
            lines.append(f"- Error: {error}")

        for warning in result["warnings"]:
            lines.append(f"- Review: {warning}")

    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--input", required=True)
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--report")

    args = parser.parse_args()

    requests = load_requests(sample=args.sample)

    if args.limit is not None:
        if args.limit <= 0:
            parser.error("--limit must be positive")

        requests = requests[:args.limit]

    input_path = Path(args.input).resolve()

    report_path = Path(args.report).resolve() if args.report else (
        CODE_DIR / "cache" / "sample_evaluation.md"
        if args.sample
        else CODE_DIR / "evaluation" / "evaluation.md"
    )

    if report_path.is_relative_to(DATASET_DIR.resolve()):
        raise ValueError("Cannot write into original dataset")

    if report_path == input_path:
        raise ValueError("Report cannot overwrite input CSV")

    coverage_errors = []
    rows = {}

    with input_path.open(
        encoding="utf-8",
        newline="",
    ) as handle:

        reader = csv.DictReader(handle)

        if reader.fieldnames != OUTPUT_COLUMNS:
            coverage_errors.append("Incorrect CSV header")

        for row in reader:
            case_id = row.get("case_id")

            if case_id in rows:
                coverage_errors.append(
                    f"Duplicate case: {case_id}"
                )

            rows[case_id] = row

    expected_ids = {r.case_id for r in requests}

    for case_id in set(rows) - expected_ids:
        coverage_errors.append(
            f"Unexpected case: {case_id}"
        )

    results = []

    for request in requests:
        if request.case_id not in rows:
            result = {
                "case_id": request.case_id,
                "verdict": "FAIL",
                "steps": [],
                "errors": ["Missing output row"],
                "warnings": [],
            }

        else:
            result = evaluate_case(
                rows[request.case_id],
                request,
                sample=args.sample,
            )

        results.append(result)

        print(
            result["case_id"],
            result["verdict"],
        )

    write_report(
        results,
        report_path,
        coverage_errors,
    )

    counts = Counter(x["verdict"] for x in results)

    summary = {
        "expected_cases": len(requests),
        "evaluated_cases": len(results),
        "verdicts": dict(counts),
        "coverage_errors": coverage_errors,
        "report": str(report_path),
    }

    print(json.dumps(summary, indent=2))

    if coverage_errors or counts["FAIL"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
