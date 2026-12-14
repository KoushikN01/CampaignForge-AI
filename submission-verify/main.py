import argparse
import json
import time

from pathlib import Path

from config import CODE_DIR, ROOT_DIR, DATASET_DIR
from tools.requests import load_requests
from agents.llm_client import GeminiClient
from agents.structured_agent import run_structured_case
from engine.output_builder import (
    OUTPUT_COLUMNS,
    serialize_output_row,
    write_output_csv,
)


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    temporary.replace(path)


def validate_row(row, case_id):
    if set(row) != set(OUTPUT_COLUMNS):
        raise ValueError("Invalid output columns")

    if row["case_id"] != case_id:
        raise ValueError("Incorrect case ID")

    if not isinstance(row["rationale"], str):
        raise ValueError("Invalid rationale")

    if not row["rationale"].strip():
        raise ValueError("Empty rationale")

    serialize_output_row(row)


def run_batch(sample=False, limit=None, resume=False,
              delay=0, output=None):

    requests = load_requests(sample=sample)

    if limit is not None:
        requests = requests[:limit]

    mode = "sample" if sample else "scored"

    checkpoint_dir = CODE_DIR / "cache" / "checkpoints" / mode
    checkpoint_dir.mkdir(parents=True, exist_ok=True)

    output_path = Path(output) if output else (
        CODE_DIR / "cache" / "sample_output_generated.csv"
        if sample else ROOT_DIR / "output.csv"
    )

    output_path = output_path.resolve()

    if output_path.is_relative_to(DATASET_DIR.resolve()):
        raise ValueError("Cannot write inside original dataset")

    rows = {}
    failures = {}
    resumed = 0
    generated = 0
    started = time.monotonic()

    with GeminiClient() as client:

        for index, request in enumerate(requests, start=1):

            case_id = request.case_id
            checkpoint = checkpoint_dir / f"{case_id}.json"

            print(
                f"\n[{index}/{len(requests)}] {case_id}",
                flush=True,
            )

            if resume and checkpoint.exists():
                try:
                    saved = json.loads(
                        checkpoint.read_text(encoding="utf-8")
                    )

                    row = saved["row"]
                    validate_row(row, case_id)

                    if not Path(saved["trace_path"]).is_file():
                        raise ValueError("Missing execution trace")

                    rows[case_id] = row
                    resumed += 1

                    print("Resumed from checkpoint")
                    continue

                except Exception as exc:
                    print(f"Invalid checkpoint: {exc}")

            try:
                row, trace_path = run_structured_case(
                    client,
                    case_id,
                    sample=sample,
                )

                validate_row(row, case_id)

                save_json(
                    checkpoint,
                    {
                        "case_id": case_id,
                        "row": row,
                        "trace_path": str(trace_path),
                    },
                )

                rows[case_id] = row
                generated += 1

                print("Completed and checkpointed")

            except Exception as exc:
                message = str(exc).replace(
                    client.api_key,
                    "[REDACTED]",
                )

                failures[case_id] = {
                    "error_type": type(exc).__name__,
                    "message": message,
                }

                print(f"FAILED: {message}")

                save_json(
                    checkpoint_dir / "failures.json",
                    failures,
                )

            if delay > 0:
                time.sleep(delay)

        usage = client.get_usage()

    ordered_rows = [
        rows[request.case_id]
        for request in requests
        if request.case_id in rows
    ]

    complete = len(ordered_rows) == len(requests)

    if not complete or (not sample and len(requests) != 500):
        output_path = output_path.with_name(
            output_path.stem + "_partial.csv"
        )

    export = write_output_csv(
        ordered_rows,
        output_path,
    )

    summary = {
        "mode": mode,
        "requested_cases": len(requests),
        "completed_cases": len(ordered_rows),
        "generated_cases": generated,
        "resumed_cases": resumed,
        "failed_cases": len(failures),
        "complete": complete,
        "elapsed_seconds": round(
            time.monotonic() - started, 3
        ),
        "output": export,
        "failures": failures,
        "session_api_usage": usage,
    }

    save_json(
        checkpoint_dir / "batch_summary.json",
        summary,
    )

    save_json(
        checkpoint_dir / "failures.json",
        failures,
    )

    print("\nBATCH SUMMARY")
    print(json.dumps(summary, indent=2))

    return summary


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--delay", type=float, default=0)
    parser.add_argument("--output")

    args = parser.parse_args()

    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")

    if args.delay < 0:
        parser.error("--delay cannot be negative")

    summary = run_batch(
        sample=args.sample,
        limit=args.limit,
        resume=args.resume,
        delay=args.delay,
        output=args.output,
    )

    if not summary["complete"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()