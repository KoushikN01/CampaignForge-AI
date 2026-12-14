
import argparse
import json


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def strings(value):
    return isinstance(value, list) and all(
        text(item) for item in value
    )


def validate_enrichment(data, evidence, request):

    keys = {
        "creative_recommendations",
        "comparisons",
        "evidence_refs",
        "rationale",
    }

    require(
        isinstance(data, dict) and set(data) == keys,
        "Invalid enrichment keys",
    )

    require(
        text(data["rationale"]),
        "Missing rationale",
    )

    known = {
        request["case_id"],
        request["campaign_id"],
    }

    ads = set()
    comparisons = {}

    id_keys = {
        "ad_id",
        "ad_variant_id",
        "scope_id",
        "delivery_id",
        "report_id",
        "limit_id",
        "segment_report_id",
        "comparison_id",
        "arm_id",
        "media_path",
        "relative_path",
        "source_path",
        "source_id",
        "campaign_id",
    }

    list_id_keys = {
        "delivery_ids",
        "report_ids",
        "ad_variant_ids",
        "scope_ids",
        "available_comparison_ids",
    }

    def walk(value):

        if isinstance(value, dict):

            for k, v in value.items():

                if k in id_keys and text(v):

                    known.add(v)

                    # Register individual carousel media paths.
                    if k == "media_path":
                        known.update(
                            path.strip()
                            for path in v.splitlines()
                            if path.strip()
                        )

                    if k in {"ad_id", "ad_variant_id"}:
                        ads.add(v)

                if (
                    k in list_id_keys
                    and isinstance(v, list)
                ):

                    known.update(
                        item for item in v
                        if text(item)
                    )

                    if k == "ad_variant_ids":
                        ads.update(
                            item for item in v
                            if text(item)
                        )

                walk(v)

        elif isinstance(value, list):

            for item in value:
                walk(item)

    walk(evidence)

    for result in evidence.values():

        if result.get("tool") == "get_comparisons":

            for comp in result["data"]:

                comparisons[comp["comparison_id"]] = {
                    arm["arm_id"]
                    for arm in comp["arms"]
                }

    for key in keys - {"rationale"}:

        require(
            isinstance(data[key], list)
            and all(
                isinstance(item, dict)
                for item in data[key]
            ),
            f"Invalid {key}",
        )

    for row in data["creative_recommendations"]:

        require(
            "ad_variant_id" in row
            and (
                row["ad_variant_id"] is None
                or (
                    text(row["ad_variant_id"])
                    and row["ad_variant_id"] in ads
                )
            ),
            "Unknown creative ad",
        )

        require(
            all(
                text(row.get(key))
                for key in (
                    "element",
                    "proposed_change",
                    "reference",
                )
            ),
            "Invalid creative fields",
        )

    for row in data["comparisons"]:

        require(
            all(
                strings(row.get(key))
                for key in (
                    "arms",
                    "varied",
                    "held_fixed",
                )
            ),
            "Invalid comparison lists",
        )

        require(
            len(set(row["arms"])) >= 2,
            "Comparison needs two distinct arms",
        )

        if row.get("status") == "analyzed":

            comparison_id = row.get("comparison_id")

            require(
                text(comparison_id)
                and comparison_id in comparisons
                and set(row["arms"])
                == comparisons[comparison_id],
                "Unknown or incomplete comparison",
            )

            require(
                text(row.get("finding")),
                "Missing finding",
            )

        else:

            require(
                row.get("status") == "proposed"
                and "comparison_id" in row
                and row["comparison_id"] is None
                and text(row.get("decision_rule")),
                "Invalid proposed comparison",
            )

    for row in data["evidence_refs"]:

        source_id = row.get("source_id")

        require(
            text(source_id)
            and source_id in known
            and text(row.get("detail")),
            "Unknown evidence source: " + str(source_id),
        )

    return data


def run_structured_case(
    client,
    case_id,
    sample=False,
):

    from agents.marketing_agent import CampaignForgeAgent
    from engine.output_builder import get_case_output

    agent = CampaignForgeAgent(client)

    result = agent.run_case(
        case_id,
        sample,
        structured=True,
    )

    row = get_case_output(
        case_id,
        sample,
        result["enrichment"],
    )

    return row, result["trace_path"]


def main():

    from agents.llm_client import GeminiClient
    from engine.output_builder import write_output_csv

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
        required=True,
    )

    args = parser.parse_args()

    with GeminiClient() as client:

        try:

            row, trace = run_structured_case(
                client,
                args.case_id,
                args.sample,
            )

            print(
                json.dumps(
                    row,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                )
            )

            print(
                write_output_csv(
                    [row],
                    args.output,
                )
            )

            print("Trace:", trace)

        finally:

            print(
                json.dumps(
                    client.get_usage(),
                    indent=2,
                )
            )


if __name__ == "__main__":
    main()
