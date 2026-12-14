
import re
from functools import lru_cache
from pathlib import Path

from config import DATASET_DIR
from tools.requests import load_requests


BRIEFS_DIR = DATASET_DIR / "campaign_briefs"

CAMPAIGN_ID_PATTERN = re.compile(
    r"Campaign\s+ID\s*\**\s*:?\s*`?(campaign_\d+)`?",
    re.IGNORECASE,
)


@lru_cache(maxsize=64)
def read_brief_file(path: Path) -> str:
    content = path.read_text(
        encoding="utf-8-sig"
    ).strip()

    if not content:
        raise ValueError(f"Empty campaign brief: {path.name}")

    return content


def extract_campaign_id(content: str) -> str:
    matches = CAMPAIGN_ID_PATTERN.findall(content)

    campaign_ids = {
        match.lower()
        for match in matches
    }

    if len(campaign_ids) != 1:
        raise ValueError(
            f"Expected one campaign ID, found: {campaign_ids}"
        )

    return next(iter(campaign_ids))


@lru_cache(maxsize=1)
def discover_briefs() -> dict[str, Path]:
    if not BRIEFS_DIR.is_dir():
        raise FileNotFoundError(
            f"Campaign briefs directory not found: {BRIEFS_DIR}"
        )

    briefs = {}

    for path in sorted(BRIEFS_DIR.rglob("*")):
        if not path.is_file():
            continue

        if path.suffix.lower() not in {".md", ".txt"}:
            continue

        content = read_brief_file(path)

        try:
            campaign_id = extract_campaign_id(content)
        except ValueError as error:
            raise ValueError(
                f"Invalid campaign brief {path.name}: {error}"
            ) from error

        if campaign_id in briefs:
            raise ValueError(
                f"Duplicate campaign ID {campaign_id}: "
                f"{briefs[campaign_id].name} and {path.name}"
            )

        briefs[campaign_id] = path

    return briefs


@lru_cache(maxsize=64)
def get_campaign_brief(campaign_id: str) -> str:
    briefs = discover_briefs()

    if campaign_id not in briefs:
        raise FileNotFoundError(
            f"Brief not found for {campaign_id}"
        )

    return read_brief_file(briefs[campaign_id])


def get_brief_evidence(campaign_id: str) -> dict:
    content = get_campaign_brief(campaign_id)
    path = discover_briefs()[campaign_id]

    return {
        "campaign_id": campaign_id,
        "source_path": path.relative_to(
            DATASET_DIR
        ).as_posix(),
        "content": content,
    }


def validate_briefs() -> dict:
    briefs = discover_briefs()

    expected_campaigns = {
        request.campaign_id
        for request in (
            load_requests() + load_requests(sample=True)
        )
    }

    available_campaigns = set(briefs)

    missing = sorted(
        expected_campaigns - available_campaigns
    )

    unexpected = sorted(
        available_campaigns - expected_campaigns
    )

    return {
        "expected": len(expected_campaigns),
        "available": len(available_campaigns),
        "missing": missing,
        "unexpected": unexpected,
        "valid": not missing and not unexpected,
    }


if __name__ == "__main__":
    import json

    print("CAMPAIGN BRIEF VALIDATION")
    print("=" * 55)

    report = validate_briefs()

    print(json.dumps(report, indent=2))

    print("\nDISCOVERED CAMPAIGN BRIEFS")

    for campaign_id, path in sorted(
        discover_briefs().items()
    ):
        print(f"[OK] {campaign_id}: {path.name}")

    if not report["valid"]:
        raise RuntimeError(
            "Campaign brief validation failed"
        )

    first_request = load_requests()[0]

    evidence = get_brief_evidence(
        first_request.campaign_id
    )

    print("\nSAMPLE CAMPAIGN BRIEF")
    print("=" * 55)

    print(f"Campaign: {evidence['campaign_id']}")
    print(f"Source: {evidence['source_path']}")
    print(evidence["content"])

    print("\nCampaign brief validation completed successfully")
