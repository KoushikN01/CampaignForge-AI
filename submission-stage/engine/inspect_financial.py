import json

from collections import Counter

from config import CACHE_DIR
from tools.requests import load_requests
from tools.briefs import get_brief_evidence
from engine.performance import get_case_performance


def inspect_financial_requests(sample=False):

    requests = [
        request
        for request in load_requests(sample)
        if request.objective == "net_value"
    ]

    records = []
    counts = Counter()

    for request in requests:

        counts["total"] += 1

        if request.outcome_value_usd is None:
            counts["missing_outcome_value"] += 1

        if request.incentive_cost_usd is None:
            counts["missing_incentive_cost"] += 1

        if (
            request.outcome_value_usd is not None
            and request.incentive_cost_usd is not None
        ):
            counts["both_structured_terms_available"] += 1

        performance = get_case_performance(
            request.case_id,
            sample,
        )

        candidates = []

        for ad in performance["advertisements"]:

            candidates.append({
                "ad_variant_id": ad["ad_variant_id"],
                "scope_id": ad["scope_id"],
                "scope_eligible": ad["scope_eligible"],
                "client_ad": ad["client_ad"],
                "ad_copy": ad["ad_copy"],
                "spend_usd": ad["spend_usd"],
                "confirmed_outcomes": ad["outcome"][
                    "confirmed_outcomes"
                ],
                "outcome_status": ad["outcome"]["status"],
                "measurement_definitions": ad["outcome"][
                    "measurement_definitions"
                ],
                "cpo_usd": ad["cpo_usd"],
                "secondary": ad["secondary"],
                "net_contribution_usd": ad[
                    "net_contribution_usd"
                ],
                "scope_max_spend_usd": ad[
                    "scope_max_spend_usd"
                ],
                "ad_max_spend_usd": ad[
                    "ad_max_spend_usd"
                ],
                "remaining_capacity": ad[
                    "remaining_capacity"
                ],
                "active_limit": ad["active_limit"],
            })

        records.append({
            "request": request.to_dict(),
            "campaign_brief": get_brief_evidence(
                request.campaign_id
            ),
            "candidates": candidates,
            "future_ad_limits": performance[
                "future_ad_limits"
            ],
        })

    return {
        "dataset": "sample" if sample else "scored",
        "counts": dict(counts),
        "records": records,
    }


def main():

    CACHE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    for sample in [True, False]:

        report = inspect_financial_requests(sample)

        filename = (
            "sample_financial_inspection.json"
            if sample
            else "scored_financial_inspection.json"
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

        print("\nDATASET:", report["dataset"])

        print(
            json.dumps(
                report["counts"],
                indent=2,
            )
        )

        for record in report["records"]:

            request = record["request"]

            print("\n" + "=" * 70)

            print("Case:", request["case_id"])
            print("Campaign:", request["campaign_id"])
            print("As of:", request["as_of"])
            print("Budget:", request["budget_usd"])
            print("Outcome value:", request["outcome_value_usd"])
            print("Incentive cost:", request["incentive_cost_usd"])
            print("Question:", request["question"])

        print("\nReport saved:", path)


if __name__ == "__main__":
    main()