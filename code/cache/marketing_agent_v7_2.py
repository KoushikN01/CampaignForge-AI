import os
import json
import argparse

from datetime import datetime, timezone
from uuid import uuid4

from google.genai import types

from agents.llm_client import GeminiClient
from agents.tool_registry import MarketingToolRegistry

from config import CODE_DIR, TRACE_DIR


PROMPT_PATH = (
    CODE_DIR / "prompts" / "marketing_agent.txt"
)


class CampaignForgeAgent:

    def __init__(self, client):

        self.client = client

        self.max_tool_rounds = max(
            1,
            int(os.getenv("GEMINI_MAX_TOOL_ROUNDS", "4"))
        )

        self.system_prompt = PROMPT_PATH.read_text(
            encoding="utf-8-sig"
        )

    def serialize(self, value):

        if hasattr(value, "model_dump"):
            return value.model_dump(
                mode="json",
                exclude_none=True,
            )

        return value

    def run_case(self, case_id, sample=False, structured=False):

        registry = MarketingToolRegistry(
            case_id,
            sample,
            client=self.client,
        )

        run_id = uuid4().hex

        trace = {
            "run_id": run_id,
            "case_id": case_id,
            "sample": sample,
            "model": self.client.model,
            "started_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "system_instruction": self.system_prompt,
            "request": registry.request,
            "events": [],
            "status": "running",
        }

        trace_dir = TRACE_DIR / (
            "sample" if sample else "scored"
        )

        trace_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        trace_path = (
            trace_dir / f"{case_id}_{run_id}.json"
        )

        usage_before = self.client.get_usage()

        history = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            "Analyze the following marketing "
                            "request. Retrieve core evidence first. "
                            "Request additional tools only when "
                            "necessary.\n\n"
                            + json.dumps(
                                registry.request,
                                ensure_ascii=False,
                            )
                        )
                    )
                ],
            )
        ]

        used_tools = set()
        used_tool_keys = set()
        collected_evidence = {}
        tool_calls = 0
        final_text = None

        try:

            for round_number in range(
                self.max_tool_rounds
            ):

                print(
                    f"[{case_id}] Reasoning round "
                    f"{round_number + 1}"
                )

                trace["events"].append({
                    "event": "model_request",
                    "round": round_number + 1,
                    "contents": [
                        self.serialize(content)
                        for content in history
                    ],
                })

                response = self.client.generate(
                    contents=history,
                    system_instruction=self.system_prompt,
                    tools=registry.declarations(),
                    case_id=case_id,
                )

                trace["events"].append({
                    "event": "model_response",
                    "round": round_number + 1,
                    "response": self.serialize(response),
                })

                calls = response.function_calls or []

                if not calls:

                    if (
                        "get_core_evidence" in used_tools
                        and response.text
                    ):
                        final_text = response.text

                    break

                history.append(
                    response.candidates[0].content
                )

                result_parts = []

                for call in calls:

                    name = call.name
                    arguments = dict(call.args or {})

                    print(f"[{case_id}] Tool: {name}")

                    
                    try:

                        tool_key = (
                            name,
                            json.dumps(
                                arguments,
                                sort_keys=True,
                                ensure_ascii=False,
                            ),
                        )

                        evidence_key = (
                            name
                            if not arguments
                            else (
                                name + ":"
                                + tool_key[1]
                            )
                        )

                        if (
                            name != "get_core_evidence"
                            and "get_core_evidence"
                            not in used_tools
                        ):

                            raise RuntimeError(
                                "Retrieve core evidence "
                                "before optional tools"
                            )

                        if tool_key in used_tool_keys:

                            result = {
                                "case_id": case_id,
                                "tool": name,
                                "arguments": arguments,
                                "message": (
                                    "Evidence already "
                                    "retrieved. Use the "
                                    "previous result."
                                ),
                            }

                        else:

                            result = registry.execute(
                                name,
                                arguments,
                            )

                            used_tools.add(name)

                            collected_evidence[
                                evidence_key
                            ] = result

                            media_failed = (
                                name == "inspect_ad_media"
                                and result["data"].get(
                                    "status"
                                ) in {
                                    "error",
                                    "partial",
                                }
                            )

                            if not media_failed:

                                used_tool_keys.add(
                                    tool_key
                                )

                    except Exception as exc:

                        result = {
                            "error": type(exc).__name__,
                            "message": str(exc).replace(
                                self.client.api_key,
                                "[REDACTED]",
                            ),
                        }


                    tool_calls += 1

                    trace["events"].append({
                        "event": "tool_execution",
                        "tool": name,
                        "arguments": arguments,
                        "result": result,
                    })

                    response_arguments = {
                        "name": name,
                        "response": result,
                    }

                    if getattr(call, "id", None):

                        response_arguments["id"] = call.id

                    result_parts.append(
                        types.Part(
                            function_response=
                                types.FunctionResponse(
                                    **response_arguments
                                )
                        )
                    )

                history.append(
                    types.Content(
                        role="user",
                        parts=result_parts,
                    )
                )

            if "get_core_evidence" not in used_tools:

                raise RuntimeError(
                    "Agent failed to retrieve required "
                    "core evidence."
                )

            if final_text is None or structured:

                print(
                    f"[{case_id}] "
                    "Final decision generation"
                )

                final_payload = {
                    "request": registry.request,
                    "retrieved_evidence": collected_evidence,
                }

                if structured:
                    final_payload["intermediate_analysis"] = final_text

                final_prompt = (
                    "Evidence collection is complete. "
                    "All available evidence is supplied below. "
                    "Do not request additional tools. "
                    "Produce the final analytical decision "
                    "using only this evidence. "
                    "Identify any unresolved limitations.\n\n"
                    + json.dumps(
                        final_payload,
                        ensure_ascii=False,
                        default=str,
                    )
                )

                final_instruction = (
                    self.system_prompt
                    + "\n\nFINAL GENERATION STAGE:\n"
                    "The tool collection stage has finished. "
                    "Do not call tools. Analyze the supplied "
                    "evidence and produce the final decision."
                )

                if structured:
                    final_instruction += "\n\n" + (CODE_DIR / "prompts" / "structured_output.txt").read_text(encoding="utf-8-sig")

                trace["events"].append({
                    "event": "final_generation_request",
                    "system_instruction": final_instruction,
                    "contents": final_prompt,
                })

                response = self.client.generate(
                    contents=final_prompt,
                    system_instruction=final_instruction,
                    json_mode=structured,
                    case_id=case_id,
                )

                trace["events"].append({
                    "event": "final_generation_response",
                    "response": self.serialize(response),
                })

                if response.function_calls:

                    raise RuntimeError(
                        "Unexpected function call during "
                        "final generation"
                    )

                final_text = response.text

                if not final_text:

                    raise RuntimeError(
                        "Empty final analytical response"
                    )

            enrichment = None
            if structured:
                from agents.structured_agent import validate_enrichment
                enrichment = validate_enrichment(json.loads(final_text), collected_evidence, registry.request)
                trace["structured_enrichment"] = enrichment

            trace["status"] = "completed"
            trace["final_response"] = final_text

            return {
                "case_id": case_id,
                "status": "completed",
                "model": self.client.model,
                "tools_used": sorted(used_tools),
                "tool_calls": tool_calls,
                "analysis": final_text,
                "enrichment": enrichment,
                "trace_path": str(trace_path),
            }

        except Exception as exc:

            trace["status"] = "failed"

            trace["error"] = str(exc).replace(
                self.client.api_key,
                "[REDACTED]",
            )

            raise

        finally:

            usage_after = self.client.get_usage()

            usage_delta = {}

            for key, value in usage_after.items():

                previous = usage_before.get(key)

                if (
                    isinstance(value, (int, float))
                    and isinstance(previous, (int, float))
                    and key != "average_tokens_per_call"
                ):

                    usage_delta[key] = value - previous

            trace["usage"] = usage_delta

            trace["tools_used"] = sorted(used_tools)

            trace["tool_calls"] = tool_calls

            trace["finished_at"] = datetime.now(
                timezone.utc
            ).isoformat()

            trace_path.write_text(
                json.dumps(
                    trace,
                    ensure_ascii=False,
                    indent=2,
                    default=str,
                ),
                encoding="utf-8",
            )

            print(
                f"[{case_id}] "
                f"Trace saved: {trace_path}"
            )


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

    args = parser.parse_args()

    with GeminiClient() as client:

        agent = CampaignForgeAgent(client)

        try:

            result = agent.run_case(
                args.case_id,
                args.sample,
            )

            print("\nMARKETING ANALYSIS\n")

            print(
                json.dumps(
                    result,
                    ensure_ascii=False,
                    indent=2,
                )
            )

        finally:

            print("\nACTUAL API USAGE")

            print(
                json.dumps(
                    client.get_usage(),
                    indent=2,
                )
            )


if __name__ == "__main__":
    main()
