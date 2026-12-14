
import csv
from dataclasses import dataclass, asdict
from datetime import date
from functools import lru_cache
from pathlib import Path

from config import (
    SCORED_REQUESTS_PATH,
    SAMPLE_REQUESTS_PATH,
)


VALID_OBJECTIVES = {
    "cost_per_outcome",
    "net_value",
    "max_confirmed_outcomes",
}

VALID_OPERATORS = {
    "<=",
    ">=",
    "<",
    ">",
    "=",
    "==",
}


def optional_float(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None

    return float(value)


@dataclass(frozen=True)
class MarketingRequest:
    case_id: str
    campaign_id: str
    question: str
    as_of: str
    decision_deadline: str
    budget_usd: float
    objective: str
    success_event: str
    outcome_value_usd: float | None
    incentive_cost_usd: float | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: float | None

    @classmethod
    def from_row(cls, row: dict) -> "MarketingRequest":
        request = cls(
            case_id=row["case_id"].strip(),
            campaign_id=row["campaign_id"].strip(),
            question=row["question"].strip(),
            as_of=row["as_of"].strip(),
            decision_deadline=row["decision_deadline"].strip(),
            budget_usd=float(row["budget_usd"]),
            objective=row["objective"].strip(),
            success_event=row["success_event"].strip(),
            outcome_value_usd=optional_float(
                row.get("outcome_value_usd")
            ),
            incentive_cost_usd=optional_float(
                row.get("incentive_cost_usd")
            ),
            secondary_metric=row["secondary_metric"].strip(),
            secondary_operator=row["secondary_operator"].strip(),
            secondary_limit_pct=optional_float(
                row.get("secondary_limit_pct")
            ),
        )

        request.validate()
        return request

    def validate(self) -> None:
        if not self.case_id or not self.campaign_id:
            raise ValueError("Missing case or campaign ID")

        if not self.question or not self.success_event:
            raise ValueError(
                f"{self.case_id}: Missing question or success event"
            )

        if self.budget_usd < 0:
            raise ValueError(
                f"{self.case_id}: Negative budget"
            )

        if self.objective not in VALID_OBJECTIVES:
            raise ValueError(
                f"{self.case_id}: Unknown objective {self.objective}"
            )

        cutoff = date.fromisoformat(self.as_of)
        deadline = date.fromisoformat(self.decision_deadline)

        if deadline < cutoff:
            raise ValueError(
                f"{self.case_id}: Deadline precedes cutoff"
            )

        if self.secondary_metric:
            if self.secondary_operator not in VALID_OPERATORS:
                raise ValueError(
                    f"{self.case_id}: Invalid secondary operator"
                )

            if self.secondary_limit_pct is None:
                raise ValueError(
                    f"{self.case_id}: Missing secondary limit"
                )

            if not 0 <= self.secondary_limit_pct <= 100:
                raise ValueError(
                    f"{self.case_id}: Invalid secondary percentage"
                )

    def to_dict(self) -> dict:
        return asdict(self)


@lru_cache(maxsize=2)
def load_requests(
    sample: bool = False,
) -> tuple[MarketingRequest, ...]:

    path: Path = (
        SAMPLE_REQUESTS_PATH
        if sample
        else SCORED_REQUESTS_PATH
    )

    requests = []
    seen_ids = set()

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:
            request = MarketingRequest.from_row(row)

            if request.case_id in seen_ids:
                raise ValueError(
                    f"Duplicate case ID: {request.case_id}"
                )

            seen_ids.add(request.case_id)
            requests.append(request)

    return tuple(requests)


def get_request(
    case_id: str,
    sample: bool = False,
) -> MarketingRequest:

    for request in load_requests(sample):
        if request.case_id == case_id:
            return request

    raise KeyError(f"Case not found: {case_id}")


def get_campaign_requests(
    campaign_id: str,
    sample: bool = False,
) -> list[MarketingRequest]:

    return [
        request
        for request in load_requests(sample)
        if request.campaign_id == campaign_id
    ]


if __name__ == "__main__":
    from collections import Counter
    import json

    scored = load_requests()
    samples = load_requests(sample=True)

    print("MARKETING REQUEST VALIDATION")
    print("=" * 55)

    print(f"Scored requests: {len(scored)}")
    print(f"Sample requests: {len(samples)}")

    campaigns = {
        request.campaign_id
        for request in scored
    }

    print(f"Scored campaigns: {len(campaigns)}")

    print("\nOBJECTIVE DISTRIBUTION")

    objectives = Counter(
        request.objective
        for request in scored
    )

    for objective, count in objectives.items():
        print(f"{objective}: {count}")

    print("\nFIRST SCORED REQUEST")

    print(
        json.dumps(
            scored[0].to_dict(),
            indent=2,
            ensure_ascii=False,
        )
    )

    print("\nSAMPLE CASE LOOKUP")

    sample = get_request("case_01", sample=True)

    print(f"Case ID: {sample.case_id}")
    print(f"Campaign: {sample.campaign_id}")
    print(f"Budget: ${sample.budget_usd:.2f}")

    print("\nRequest validation completed successfully")
