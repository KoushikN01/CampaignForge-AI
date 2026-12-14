import argparse
import hashlib
import json
import math
import uuid

from datetime import datetime, timezone

from google.genai import types

from config import CODE_DIR, CACHE_DIR, TRACE_DIR
from agents.llm_client import GeminiClient

from tools.media import (
    get_ad_media,
    resolve_media_path,
)


PROMPT_PATH = (
    CODE_DIR / "prompts" / "media_analysis.txt"
)

MEDIA_CACHE_DIR = CACHE_DIR / "media_analysis"
MEDIA_TRACE_DIR = TRACE_DIR / "media"

MAX_INLINE_BYTES = 15 * 1024 * 1024

LIST_FIELDS = (
    "visible_products",
    "visible_text",
    "brand_elements",
    "calls_to_action",
    "offers",
    "visual_elements",
    "timeline",
    "audio_observations",
    "uncertainties",
)


def utc_now():

    return datetime.now(
        timezone.utc
    ).isoformat()


def make_cache_key(
    media_hash,
    model,
    prompt,
    mime_type,
):

    payload = json.dumps(
        {
            "media_hash": media_hash,
            "model": model,
            "prompt": prompt,
            "mime_type": mime_type,
        },
        sort_keys=True,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def validate_cta_item(item):
    if isinstance(item, str):
        if not item.strip():
            raise ValueError("CTA text cannot be empty")
        return

    if not isinstance(item, dict):
        raise ValueError("CTA must be a string or object")

    text = item.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Structured CTA requires text")

    timestamp = item.get("timestamp")
    if timestamp is not None:
        if isinstance(timestamp, str):
            parts = timestamp.split(":")
            if (
                len(parts) not in (2, 3)
                or not all(part.isascii() and part.isdigit() for part in parts)
            ):
                raise ValueError("Invalid CTA timestamp format")
            if any(int(part) >= 60 for part in parts[1:]):
                raise ValueError("Invalid CTA timestamp value")
        else:
            validate_timestamp(timestamp, "CTA timestamp")

    seconds = item.get("timestamp_seconds")
    if seconds is not None:
        validate_timestamp(seconds, "CTA timestamp_seconds")


def validate_timestamp(value, field):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or value < 0
        or (isinstance(value, float) and not math.isfinite(value))
    ):
        raise ValueError(f"Invalid {field}")


def validate_visual_analysis(analysis, media_type):
    if not isinstance(analysis, dict):
        raise ValueError("Media analysis must be a JSON object")

    summary = analysis.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Missing visual summary")

    for field in LIST_FIELDS:
        items = analysis.get(field)
        if not isinstance(items, list):
            raise ValueError(f"Invalid media field: {field}")

        if field == "timeline":
            continue

        if field == "calls_to_action":
            for item in items:
                validate_cta_item(item)
            continue

        if any(not isinstance(item, str) for item in items):
            raise ValueError(f"Invalid list item: {field}")

    opening = analysis.get("opening_scene")
    if opening is not None and not isinstance(opening, str):
        raise ValueError("Invalid opening scene")

    if media_type == "image":
        if analysis["timeline"]:
            raise ValueError("Image cannot contain video timeline")
        if opening is not None:
            raise ValueError("Image opening scene must be null")

    for entry in analysis["timeline"]:
        if not isinstance(entry, dict):
            raise ValueError("Invalid timeline entry")

        start = entry.get("start_seconds")
        end = entry.get("end_seconds")

        validate_timestamp(start, "video timestamp")
        validate_timestamp(end, "video timestamp")

        if end < start:
            raise ValueError("Invalid timestamp ordering")

        observation = entry.get("observation")
        if not isinstance(observation, str) or not observation.strip():
            raise ValueError("Missing timeline observation")

    return analysis


class MediaAnalyzer:

    def __init__(self, client):

        self.client = client

        self.prompt = PROMPT_PATH.read_text(
            encoding="utf-8"
        )

        MEDIA_CACHE_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        MEDIA_TRACE_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.stats = {
            "cache_hits": 0,
            "cache_misses": 0,
            "successful_analyses": 0,
            "failed_analyses": 0,
        }

    def write_trace(self, trace):

        trace_path = (
            MEDIA_TRACE_DIR
            / f'{trace["run_id"]}.json'
        )

        trace_path.write_text(
            json.dumps(
                trace,
                indent=2,
                ensure_ascii=False,
                default=str,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        return trace_path.name

    def analyze_file(
        self,
        media,
        case_id=None,
    ):

        if media["status"] != "available":

            return {
                "status": "unavailable",
                "media_path": media.get(
                    "media_path"
                ),
            }

        cache_key = make_cache_key(
            media["sha256"],
            self.client.model,
            self.prompt,
            media["mime_type"],
        )

        cache_path = (
            MEDIA_CACHE_DIR
            / f"{cache_key}.json"
        )

        if cache_path.is_file():

            try:

                cached = json.loads(
                    cache_path.read_text(
                        encoding="utf-8"
                    )
                )

                if (
                    cached["cache_key"] != cache_key
                    or cached["sha256"]
                    != media["sha256"]
                    or cached["model"]
                    != self.client.model
                ):
                    raise ValueError(
                        "Cache identity mismatch"
                    )

                validate_visual_analysis(
                    cached["analysis"],
                    media["media_type"],
                )

                self.stats["cache_hits"] += 1

                return {
                    **cached,
                    "media_path": media["media_path"],
                    "relative_path": media[
                        "relative_path"
                    ],
                    "cache_hit": True,
                }

            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
            ):

                pass

        self.stats["cache_misses"] += 1

        trace = {
            "run_id": uuid.uuid4().hex,
            "case_id": case_id,
            "model": self.client.model,
            "started_at": utc_now(),
            "media_path": media["media_path"],
            "sha256": media["sha256"],
            "mime_type": media["mime_type"],
            "size_bytes": media["size_bytes"],
            "system_instruction": self.prompt,
            "status": "started",
        }

        try:

            path = resolve_media_path(
                media["media_path"]
            )

            if path.stat().st_size > MAX_INLINE_BYTES:

                raise ValueError(
                    "Media exceeds inline size limit"
                )

            media_bytes = path.read_bytes()

            actual_hash = hashlib.sha256(
                media_bytes
            ).hexdigest()

            if actual_hash != media["sha256"]:

                raise ValueError(
                    "Media content hash changed"
                )

            media_part = types.Part.from_bytes(
                data=media_bytes,
                mime_type=media["mime_type"],
            )

            request_text = (
                "Inspect this actual "
                f'{media["media_type"]} '
                "and return the required "
                "visual evidence JSON."
            )

            trace["request_text"] = request_text

            content = types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=request_text
                    ),
                    media_part,
                ],
            )

            response = self.client.generate(
                contents=[content],
                system_instruction=self.prompt,
                json_mode=True,
                case_id=case_id,
            )

            trace["model_response"] = (
                response.model_dump(
                    mode="json",
                    exclude_none=True,
                )
            )

            if not response.text:

                raise ValueError(
                    "Gemini returned no visual analysis"
                )

            analysis = json.loads(
                response.text
            )

            validate_visual_analysis(
                analysis,
                media["media_type"],
            )

            result = {
                "status": "analyzed",
                "cache_key": cache_key,
                "model": self.client.model,
                "sha256": media["sha256"],
                "mime_type": media["mime_type"],
                "media_type": media["media_type"],
                "analyzed_at": utc_now(),
                "trace_id": trace["run_id"],
                "analysis": analysis,
            }

            temporary_path = cache_path.with_suffix(
                f'.{trace["run_id"]}.tmp'
            )

            temporary_path.write_text(
                json.dumps(
                    result,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            temporary_path.replace(cache_path)

            self.stats[
                "successful_analyses"
            ] += 1

            trace["status"] = "completed"

            return {
                **result,
                "media_path": media["media_path"],
                "relative_path": media[
                    "relative_path"
                ],
                "cache_hit": False,
            }

        except Exception as exc:

            self.stats[
                "failed_analyses"
            ] += 1

            message = str(exc).replace(
                self.client.api_key,
                "[REDACTED]",
            )

            trace["status"] = "failed"
            trace["error_type"] = type(exc).__name__
            trace["error"] = message

            return {
                "status": "error",
                "media_path": media["media_path"],
                "error_type": type(exc).__name__,
                "error": message,
            }

        finally:

            trace["finished_at"] = utc_now()

            self.write_trace(trace)

    def analyze_ad(
        self,
        ad_id,
        case_id=None,
    ):

        source = get_ad_media(ad_id)

        advertisement = source["advertisement"]
        collection = source["media"]

        results = []

        for media in collection["files"]:

            result = self.analyze_file(
                media,
                case_id=case_id,
            )

            results.append({
                "position": media["position"],
                **result,
            })

        successful = sum(
            result["status"] == "analyzed"
            for result in results
        )

        if not results:
            status = "no_media"

        elif successful == len(results):
            status = "analyzed"

        elif successful:
            status = "partial"

        else:
            status = "error"

        return {
            "ad_id": ad_id,
            "campaign_id": advertisement[
                "campaign_id"
            ],
            "brand": advertisement["brand"],
            "ad_source": advertisement["ad_source"],
            "ad_copy": advertisement["ad_copy"],
            "cta": advertisement["cta"],
            "collection_type": collection[
                "collection_type"
            ],
            "collection_sha256": collection.get(
                "collection_sha256"
            ),
            "status": status,
            "file_count": len(results),
            "analyzed_file_count": successful,
            "visual_evidence": results,
        }

    def get_stats(self):

        return dict(self.stats)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--ad-id",
        required=True,
    )

    parser.add_argument(
        "--case-id",
        default=None,
    )

    args = parser.parse_args()

    with GeminiClient() as client:

        analyzer = MediaAnalyzer(client)

        result = analyzer.analyze_ad(
            args.ad_id,
            case_id=args.case_id,
        )

        print("\nVISUAL EVIDENCE")

        print(
            json.dumps(
                result,
                indent=2,
                ensure_ascii=False,
            )
        )

        print("\nMEDIA CACHE STATISTICS")

        print(
            json.dumps(
                analyzer.get_stats(),
                indent=2,
            )
        )

        print("\nAPI USAGE")

        print(
            json.dumps(
                client.get_usage(),
                indent=2,
            )
        )

        if result["status"] in {
            "error",
            "partial",
        }:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
