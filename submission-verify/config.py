
from pathlib import Path


CODE_DIR = Path(__file__).resolve().parent
ROOT_DIR = CODE_DIR.parent
DATASET_DIR = ROOT_DIR / "dataset"

CACHE_DIR = CODE_DIR / "cache"
TRACE_DIR = CODE_DIR / "traces"

SCORED_REQUESTS_PATH = DATASET_DIR / "marketing_requests.csv"
SAMPLE_REQUESTS_PATH = DATASET_DIR / "sample_marketing_requests.csv"

OUTPUT_PATH = ROOT_DIR / "output.csv"

DATABASE_NAMES = (
    "ads",
    "case_scopes",
    "delivery_report",
    "outcome_reports",
    "secondary_reports",
    "ad_limits",
    "ab_tests",
    "video_segment_metrics",
)


def get_database_path(name: str) -> Path:
    if name not in DATABASE_NAMES:
        raise ValueError(f"Unknown database: {name}")

    matches = list(DATASET_DIR.rglob(f"{name}.sqlite"))

    if not matches:
        raise FileNotFoundError(f"Database not found: {name}")

    if len(matches) > 1:
        raise RuntimeError(f"Multiple databases found: {name}")

    return matches[0]


def validate_environment() -> None:
    if not DATASET_DIR.is_dir():
        raise FileNotFoundError(f"Dataset not found: {DATASET_DIR}")

    for name in DATABASE_NAMES:
        get_database_path(name)

    for path in (SCORED_REQUESTS_PATH, SAMPLE_REQUESTS_PATH):
        if not path.is_file():
            raise FileNotFoundError(f"Request file not found: {path}")

    CACHE_DIR.mkdir(exist_ok=True)
    TRACE_DIR.mkdir(exist_ok=True)


if __name__ == "__main__":
    validate_environment()

    print("Environment validation successful")
    print(f"Dataset: {DATASET_DIR}")

    for name in DATABASE_NAMES:
        print(f"[OK] {name}: {get_database_path(name).name}")

    print("[OK] Marketing request files")
    print("[OK] Cache directory")
    print("[OK] Trace directory")
