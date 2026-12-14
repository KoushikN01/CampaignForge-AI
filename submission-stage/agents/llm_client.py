
import os
import time
import json
from datetime import datetime, timezone

from dotenv import load_dotenv
from google import genai
from google.genai import types

from config import ROOT_DIR, TRACE_DIR


class GeminiClient:

    def __init__(self):

        load_dotenv(ROOT_DIR / ".env", override=True)

        api_key = os.getenv(
            "GEMINI_API_KEY", ""
        ).strip()

        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing"
            )

        self.api_key = api_key
        self.run_id = os.getenv(
            "CAMPAIGNFORGE_RUN_ID",
            "development",
            )

        self.model = os.getenv(
            "GEMINI_MODEL",
            "gemini-2.5-flash-lite",
        ).strip()

        self.temperature = float(
            os.getenv("GEMINI_TEMPERATURE", "0.1")
        )

        self.max_output_tokens = int(
            os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192")
        )

        self.max_retries = int(
            os.getenv("GEMINI_MAX_RETRIES", "3")
        )

        self.client = genai.Client(
            api_key=api_key
        )

        self.usage = {
            "provider": "google",
            "model": self.model,
            "api_attempts": 0,
            "successful_calls": 0,
            "failed_attempts": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "thinking_tokens": 0,
            "cached_input_tokens": 0,
            "total_tokens": 0,
            "latency_seconds": 0.0,
            "calls_without_usage_metadata": 0,
        }

        TRACE_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.trace_path = (
            TRACE_DIR / "api_usage.jsonl"
        )

    def write_trace(self, event):

        event = {
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "provider": "google",
            "model": self.model,
            "run_id": self.run_id,
            **event,
        }

        with self.trace_path.open(
            "a",
            encoding="utf-8",
        ) as file:

            file.write(
                json.dumps(
                    event,
                    ensure_ascii=False,
                    default=str,
                ) + "\n"
            )

    def record_usage(
        self,
        response,
        elapsed,
        case_id=None,
    ):

        metadata = response.usage_metadata

        if metadata is None:
            self.usage[
                "calls_without_usage_metadata"
            ] += 1

        token_counts = {
            "input_tokens": int(
                getattr(
                    metadata,
                    "prompt_token_count",
                    0,
                ) or 0
            ),

            "output_tokens": int(
                getattr(
                    metadata,
                    "candidates_token_count",
                    0,
                ) or 0
            ),

            "thinking_tokens": int(
                getattr(
                    metadata,
                    "thoughts_token_count",
                    0,
                ) or 0
            ),

            "cached_input_tokens": int(
                getattr(
                    metadata,
                    "cached_content_token_count",
                    0,
                ) or 0
            ),

            "total_tokens": int(
                getattr(
                    metadata,
                    "total_token_count",
                    0,
                ) or 0
            ),
        }

        for key, value in token_counts.items():
            self.usage[key] += value

        self.usage["successful_calls"] += 1
        self.usage["latency_seconds"] += elapsed

        self.write_trace({
            "event": "generation_success",
            "case_id": case_id,
            "latency_seconds": elapsed,
            "usage_metadata_available":
                metadata is not None,
            "usage": token_counts,
        })

    def generate(
        self,
        contents,
        system_instruction=None,
        tools=None,
        json_mode=False,
        case_id=None,
    ):

        if tools and json_mode:
            raise ValueError(
                "Use tool calling and final JSON "
                "generation in separate stages."
            )

        config = {
            "temperature": self.temperature,
            "max_output_tokens":
                self.max_output_tokens,
            "automatic_function_calling":
                types.AutomaticFunctionCallingConfig(
                    disable=True
                ),
        }

        if system_instruction:
            config["system_instruction"] = (
                system_instruction
            )

        if tools:
            config["tools"] = tools

        if json_mode:
            config["response_mime_type"] = (
                "application/json"
            )

        generation_config = (
            types.GenerateContentConfig(
                **config
            )
        )

        for attempt in range(
            self.max_retries + 1
        ):

            self.usage["api_attempts"] += 1

            started = time.perf_counter()

            try:

                response = (
                    self.client.models.generate_content(
                        model=self.model,
                        contents=contents,
                        config=generation_config,
                    )
                )

            except Exception as exc:

                elapsed = (
                    time.perf_counter() - started
                )

                self.usage[
                    "failed_attempts"
                ] += 1

                self.usage[
                    "latency_seconds"
                ] += elapsed

                status_code = getattr(
                    exc,
                    "code",
                    None,
                )

                self.write_trace({
                    "event": "generation_error",
                    "case_id": case_id,
                    "attempt": attempt + 1,
                    "error_type": type(exc).__name__,
                    "status_code": status_code,
                    "latency_seconds": elapsed,
                })

                retryable = status_code in {
                    429, 500, 502, 503, 504
                }

                if (
                    not retryable
                    or attempt >= self.max_retries
                ):

                    message = str(exc).replace(
                        self.api_key,
                        "[REDACTED]",
                    )

                    raise RuntimeError(
                        f"Gemini generation failed: "
                        f"{message}"
                    ) from None

                delay = min(
                    30,
                    2 ** (attempt + 1),
                )

                print(
                    f"Temporary API error "
                    f"({status_code}). "
                    f"Retrying in {delay}s..."
                )

                time.sleep(delay)
                continue

            elapsed = (
                time.perf_counter() - started
            )

            self.record_usage(
                response,
                elapsed,
                case_id,
            )

            return response

        raise RuntimeError(
            "Generation attempts exhausted"
        )

    def get_usage(self):

        result = dict(self.usage)

        calls = result["successful_calls"]

        result["average_tokens_per_call"] = (
            result["total_tokens"] / calls
            if calls
            else None
        )

        return result

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):
        self.close()
