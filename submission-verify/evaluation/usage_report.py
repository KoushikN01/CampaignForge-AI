
import argparse
import json
import math
import sys

from collections import defaultdict
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE_DIR))

from config import TRACE_DIR


TOKEN_FIELDS = (
    "input_tokens",
    "output_tokens",
    "thinking_tokens",
    "cached_input_tokens",
    "total_tokens",
)


def new_usage():
    return {
        "api_attempts": 0,
        "successful_calls": 0,
        "failed_attempts": 0,
        "calls_without_usage_metadata": 0,
        "latency_seconds": 0.0,
        **{field: 0 for field in TOKEN_FIELDS},
    }


def collect_usage(path, run_id):
    groups = defaultdict(new_usage)
    case_ids = set()
    malformed = 0
    matched = 0

    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                malformed += 1
                continue

            if event.get("run_id", "development") != run_id:
                continue

            event_type = event.get("event")

            if event_type not in {
                "generation_success",
                "generation_error",
            }:
                continue

            matched += 1

            key = (
                event.get("provider", "unknown"),
                event.get("model", "unknown"),
            )

            usage = groups[key]

            usage["api_attempts"] += 1
            usage["latency_seconds"] += float(
                event.get("latency_seconds", 0)
            )

            if event.get("case_id"):
                case_ids.add(event["case_id"])

            if event_type == "generation_error":
                usage["failed_attempts"] += 1
                continue

            usage["successful_calls"] += 1

            if not event.get("usage_metadata_available"):
                usage["calls_without_usage_metadata"] += 1

            tokens = event.get("usage") or {}

            for field in TOKEN_FIELDS:
                usage[field] += int(tokens.get(field, 0))

    return groups, case_ids, malformed, matched


def estimate_cost(
    usage,
    input_price,
    output_price,
    cached_price,
):
    cached = usage["cached_input_tokens"]
    total_input = usage["input_tokens"]

    if cached > total_input:
        raise ValueError("Invalid cached token accounting")

    uncached = total_input - cached

    output = (
        usage["output_tokens"]
        + usage["thinking_tokens"]
    )

    return (
        uncached * input_price
        + cached * cached_price
        + output * output_price
    ) / 1_000_000


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-id",
        required=True,
    )

    parser.add_argument(
        "--input-price",
        type=float,
    )

    parser.add_argument(
        "--output-price",
        type=float,
    )

    parser.add_argument(
        "--cached-price",
        type=float,
    )

    parser.add_argument(
        "--report",
        default=str(
            CODE_DIR / "evaluation" / "usage_report.md"
        ),
    )

    args = parser.parse_args()

    prices = (
        args.input_price,
        args.output_price,
        args.cached_price,
    )

    if any(
        price is not None
        and (
            not math.isfinite(price)
            or price < 0
        )
        for price in prices
    ):
        parser.error("Prices must be finite and nonnegative")

    groups, case_ids, malformed, matched = collect_usage(
        TRACE_DIR / "api_usage.jsonl",
        args.run_id,
    )

    if not matched:
        raise SystemExit(
            f"No usage records found for {args.run_id}"
        )

    if len(groups) > 1 and all(
        price is not None for price in prices
    ):
        parser.error(
            "Multiple models require separate pricing"
        )

    totals = new_usage()

    lines = [
        "# CampaignForge AI - API Usage Report",
        "",
        f"Run ID: {args.run_id}",
        "",
        f"Distinct case IDs with API activity: {len(case_ids)}",
        f"Malformed usage records in source log: {malformed}",
        "",
        "Token counts are taken from provider usage metadata.",
        "Costs are estimates, not verified billing charges.",
        "",
    ]

    estimated_total = 0.0
    pricing_available = all(
        price is not None for price in prices
    )

    for (provider, model), usage in sorted(groups.items()):
        lines.extend([
            f"## {provider} / {model}",
            "",
        ])

        for field, value in usage.items():
            totals[field] += value

            if isinstance(value, float):
                value = round(value, 4)

            lines.append(f"- {field}: {value}")

        calls = usage["successful_calls"]

        average = (
            usage["total_tokens"] / calls
            if calls else None
        )

        lines.append(
            f"- Average tokens per successful call: {average}"
        )

        if pricing_available:
            cost = estimate_cost(
                usage,
                args.input_price,
                args.output_price,
                args.cached_price,
            )

            estimated_total += cost

            lines.append(
                f"- Estimated cost: USD {cost:.6f}"
            )

        else:
            lines.append(
                "- Estimated cost: unavailable; "
                "verified pricing not supplied."
            )

        lines.append("")

    lines.extend([
        "## Cumulative run totals",
        "",
    ])

    for field, value in totals.items():
        if isinstance(value, float):
            value = round(value, 4)

        lines.append(f"- {field}: {value}")

    calls = totals["successful_calls"]

    average = (
        totals["total_tokens"] / calls
        if calls else None
    )

    lines.append(
        f"- Average tokens per successful call: {average}"
    )

    if pricing_available:
        lines.extend([
            "",
            "## Pricing assumptions",
            "",
            f"- Input USD per million: {args.input_price}",
            f"- Output USD per million: {args.output_price}",
            f"- Cached input USD per million: {args.cached_price}",
            f"- Estimated total USD: {estimated_total:.6f}",
        ])

    lines.extend([
        "",
        "## Limitations",
        "",
        "- Failed requests may lack billing metadata.",
        "- Thinking tokens are included in estimated output charges.",
        "- Cached input is not counted twice.",
        "- Cache storage charges and taxes are excluded.",
        "- Previously cached media may have development-time costs.",
        "- Calls without usage metadata are not estimated.",
        "- Distinct case IDs do not establish completed case coverage.",
        "- Repeated attempts with the same run ID are included.",
        "- Actual provider billing may differ.",
    ])

    report = Path(args.report).resolve()

    if report.is_relative_to(
        (CODE_DIR.parent / "dataset").resolve()
    ):
        raise ValueError("Cannot write into original dataset")

    report.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    report.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(json.dumps({
        "run_id": args.run_id,
        "cases_with_api_activity": len(case_ids),
        "matched_events": matched,
        "malformed_records": malformed,
        "usage": totals,
        "estimated_cost_usd": (
            round(estimated_total, 6)
            if pricing_available else None
        ),
        "report": str(report),
    }, indent=2))


if __name__ == "__main__":
    main()
