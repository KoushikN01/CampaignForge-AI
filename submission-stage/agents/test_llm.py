
import json

from google.genai import types

from agents.llm_client import GeminiClient

from engine.metrics import calculate_cpo


def test_text_generation(client):

    print("\nTEST 1: TEXT GENERATION")

    response = client.generate(
        contents=(
            "In one sentence, explain why "
            "marketing teams should distinguish "
            "pending outcomes from confirmed zero "
            "outcomes."
        ),
        system_instruction=(
            "You are a concise marketing analyst."
        ),
        case_id="development_text_test",
    )

    if not response.text:
        raise RuntimeError(
            "No text response received"
        )

    print(response.text)

    print("Text generation: PASSED")


def test_tool_calling(client):

    print("\nTEST 2: FUNCTION CALLING")

    declaration = types.FunctionDeclaration(
        name="calculate_cost_per_outcome",
        description=(
            "Calculate cost per confirmed "
            "marketing outcome."
        ),
        parameters={
            "type": "OBJECT",
            "properties": {
                "spend_usd": {
                    "type": "NUMBER",
                    "description":
                        "Total historical spend in USD",
                },
                "confirmed_outcomes": {
                    "type": "INTEGER",
                    "description":
                        "Confirmed outcome count",
                },
            },
            "required": [
                "spend_usd",
                "confirmed_outcomes",
            ],
        },
    )

    tool = types.Tool(
        function_declarations=[
            declaration
        ]
    )

    question = (
        "An advertisement spent 240 USD "
        "and generated 30 confirmed outcomes. "
        "Use the available calculation tool "
        "to determine the cost per outcome."
    )

    history = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(
                    text=question
                )
            ],
        )
    ]

    response = client.generate(
        contents=history,
        tools=[tool],
        system_instruction=(
            "You must use the calculation tool "
            "for numerical calculations. "
            "Do not calculate mentally."
        ),
        case_id="development_tool_test",
    )

    calls = response.function_calls or []

    if not calls:
        raise RuntimeError(
            "Model did not request a tool call"
        )

    if len(calls) != 1:
        raise RuntimeError(
            "Expected exactly one tool call"
        )

    call = calls[0]

    if call.name != "calculate_cost_per_outcome":
        raise RuntimeError(
            "Unexpected tool requested"
        )

    arguments = dict(call.args or {})

    print("Tool requested:", call.name)
    print("Arguments:", arguments)

    if (
        arguments.get("spend_usd") != 240
        or arguments.get("confirmed_outcomes") != 30
    ):
        raise RuntimeError(
            "Unexpected tool arguments"
        )

    result = calculate_cpo(
        arguments["spend_usd"],
        arguments["confirmed_outcomes"],
    )

    if result != 8.0:
        raise RuntimeError(
            "Incorrect tool calculation"
        )

    tool_result = {
        "cost_per_outcome_usd": result
    }

    print("Actual tool result:", tool_result)

    client.write_trace({
        "event": "tool_execution",
        "case_id": "development_tool_test",
        "tool_name": call.name,
        "arguments": arguments,
        "result": tool_result,
    })

    history.append(
        response.candidates[0].content
    )

    response_arguments = {
        "name": call.name,
        "response": tool_result,
    }

    if getattr(call, "id", None):
        response_arguments["id"] = call.id

    history.append(
        types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=
                        types.FunctionResponse(
                            **response_arguments
                        )
                )
            ],
        )
    )

    final_response = client.generate(
        contents=history,
        tools=[tool],
        system_instruction=(
            "Use the returned calculation result "
            "to provide the final answer. "
            "Do not request another calculation."
        ),
        case_id="development_tool_test",
    )

    if final_response.function_calls:
        raise RuntimeError(
            "Unexpected additional tool call"
        )

    if not final_response.text:
        raise RuntimeError(
            "Missing final model response"
        )

    print("Final model response:")
    print(final_response.text)

    print("Function calling: PASSED")


def main():

    with GeminiClient() as client:

        print("Model:", client.model)

        try:

            test_text_generation(client)

            test_tool_calling(client)

            print("\nALL LLM SMOKE TESTS PASSED")

        finally:

            print("\nACTUAL API USAGE")

            print(json.dumps(
                client.get_usage(),
                indent=2,
            ))


if __name__ == "__main__":
    main()
