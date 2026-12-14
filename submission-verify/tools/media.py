
import hashlib
import json

from collections import Counter
from functools import lru_cache
from pathlib import Path

from config import DATASET_DIR, CACHE_DIR
from tools.database import fetch_all


SUPPORTED_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


def split_media_paths(media_path):

    if not media_path:
        return []

    return [
        path.strip()
        for path in media_path.splitlines()
        if path.strip()
    ]


@lru_cache(maxsize=512)
def resolve_media_path(media_path):

    if not media_path or not media_path.strip():
        return None

    dataset_root = DATASET_DIR.resolve()

    relative_path = Path(
        media_path.replace("\\", "/")
    )

    if relative_path.is_absolute() or relative_path.drive:
        raise ValueError(
            "Absolute media paths are not allowed"
        )

    if ".." in relative_path.parts:
        raise ValueError(
            "Parent directory traversal is not allowed"
        )

    if (
        relative_path.parts
        and relative_path.parts[0].lower() == "dataset"
    ):

        relative_path = Path(
            *relative_path.parts[1:]
        )

    path = (
        dataset_root / relative_path
    ).resolve()

    if not path.is_relative_to(dataset_root):

        raise ValueError(
            "Media path escapes dataset directory"
        )

    if not path.is_file():

        raise FileNotFoundError(
            f"Media file not found: {media_path}"
        )

    return path


def calculate_sha256(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:

        while chunk := file.read(1024 * 1024):

            digest.update(chunk)

    return digest.hexdigest()


def inspect_media_file(media_path):

    if not media_path or not media_path.strip():

        return {
            "status": "no_media",
            "media_path": media_path,
        }

    try:

        path = resolve_media_path(media_path)

        mime_type = SUPPORTED_MEDIA_TYPES.get(
            path.suffix.lower()
        )

        if mime_type is None:

            return {
                "status": "unsupported_media",
                "media_path": media_path,
                "extension": path.suffix,
            }

        size_bytes = path.stat().st_size

        if size_bytes == 0:

            return {
                "status": "empty_file",
                "media_path": media_path,
            }

        return {
            "status": "available",
            "media_path": media_path,
            "relative_path": path.relative_to(
                DATASET_DIR.resolve()
            ).as_posix(),
            "filename": path.name,
            "mime_type": mime_type,
            "media_type": mime_type.split("/")[0],
            "size_bytes": size_bytes,
            "size_mb": round(
                size_bytes / (1024 * 1024),
                4,
            ),
            "sha256": calculate_sha256(path),
        }

    except (ValueError, OSError) as exc:

        return {
            "status": "error",
            "media_path": media_path,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }


def inspect_media_collection(
    media_path,
    file_cache=None,
):

    paths = split_media_paths(media_path)

    if not paths:

        return {
            "status": "no_media",
            "media_path": media_path,
            "collection_type": "none",
            "file_count": 0,
            "available_count": 0,
            "error_count": 0,
            "files": [],
        }

    if file_cache is None:
        file_cache = {}

    files = []

    for position, path in enumerate(
        paths,
        start=1,
    ):

        if path not in file_cache:

            file_cache[path] = (
                inspect_media_file(path)
            )

        files.append({
            **file_cache[path],
            "position": position,
        })

    available = [
        file
        for file in files
        if file["status"] == "available"
    ]

    error_count = len(files) - len(available)

    if not available:
        status = "error"

    elif error_count:
        status = "partial"

    else:
        status = "available"

    media_types = {
        file["media_type"]
        for file in available
    }

    if len(paths) == 1:

        collection_type = (
            available[0]["media_type"]
            if available
            else "unknown"
        )

    elif media_types == {"image"} and not error_count:

        collection_type = "image_carousel"

    elif media_types == {"video"} and not error_count:

        collection_type = "video_collection"

    else:

        collection_type = "media_collection"

    collection_hash = None

    if status == "available":

        ordered_hashes = [
            file["sha256"]
            for file in files
        ]

        collection_hash = hashlib.sha256(
            "|".join(
                ordered_hashes
            ).encode("utf-8")
        ).hexdigest()

    return {
        "status": status,
        "media_path": media_path,
        "collection_type": collection_type,
        "file_count": len(files),
        "available_count": len(available),
        "error_count": error_count,
        "collection_sha256": collection_hash,
        "files": files,
    }


def get_ad_media(ad_id):

    rows = fetch_all(
        "ads",
        """
        SELECT
            ad_id,
            campaign_id,
            brand,
            ad_source,
            ad_copy,
            cta,
            media_path
        FROM ads
        WHERE ad_id = ?
        """,
        (ad_id,),
    )

    if not rows:

        raise KeyError(
            f"Unknown advertisement: {ad_id}"
        )

    advertisement = rows[0]

    return {
        "advertisement": advertisement,
        "media": inspect_media_collection(
            advertisement["media_path"]
        ),
    }


def build_media_inventory():

    advertisements = fetch_all(
        "ads",
        """
        SELECT
            ad_id,
            campaign_id,
            brand,
            ad_source,
            media_path
        FROM ads
        ORDER BY ad_id
        """,
    )

    counters = Counter()
    file_cache = {}

    unique_media = {}
    unique_hashes = set()

    results = []

    for advertisement in advertisements:

        collection = inspect_media_collection(
            advertisement["media_path"],
            file_cache,
        )

        counters["advertisements"] += 1

        counters[
            collection["status"]
        ] += 1

        counters[
            collection["collection_type"]
            + "_advertisements"
        ] += 1

        counters["media_references"] += (
            collection["file_count"]
        )

        counters["failed_file_references"] += (
            collection["error_count"]
        )

        for file in collection["files"]:

            if file["status"] != "available":
                continue

            unique_media[
                file["relative_path"]
            ] = {
                key: value
                for key, value in file.items()
                if key != "position"
            }

            unique_hashes.add(
                file["sha256"]
            )

        results.append({
            **advertisement,
            "media": collection,
        })

    media_type_counts = Counter(
        file["media_type"]
        for file in unique_media.values()
    )

    return {
        "summary": {
            "advertisements": counters[
                "advertisements"
            ],
            "advertisements_with_media": counters[
                "available"
            ],
            "advertisements_without_media": counters[
                "no_media"
            ],
            "partial_media_advertisements": counters[
                "partial"
            ],
            "media_errors": counters[
                "error"
            ],
            "single_image_advertisements": counters[
                "image_advertisements"
            ],
            "single_video_advertisements": counters[
                "video_advertisements"
            ],
            "carousel_advertisements": counters[
                "image_carousel_advertisements"
            ],
            "media_references": counters[
                "media_references"
            ],
            "failed_file_references": counters[
                "failed_file_references"
            ],
            "unique_media_paths": len(
                unique_media
            ),
            "unique_media_hashes": len(
                unique_hashes
            ),
            "unique_images": media_type_counts[
                "image"
            ],
            "unique_videos": media_type_counts[
                "video"
            ],
            "duplicate_content_paths": (
                len(unique_media)
                - len(unique_hashes)
            ),
            "total_unique_path_size_mb": round(
                sum(
                    file["size_bytes"]
                    for file in unique_media.values()
                ) / (1024 * 1024),
                4,
            ),
        },
        "unique_media": list(
            unique_media.values()
        ),
        "advertisements": results,
    }


def main():

    inventory = build_media_inventory()

    CACHE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        CACHE_DIR / "media_inventory.json"
    )

    output_path.write_text(
        json.dumps(
            inventory,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\nMEDIA INVENTORY")

    print(
        json.dumps(
            inventory["summary"],
            indent=2,
        )
    )

    print("\nCAROUSEL ADVERTISEMENTS")

    for row in inventory["advertisements"]:

        media = row["media"]

        if media["collection_type"] == "image_carousel":

            print(
                row["ad_id"],
                row["brand"],
                f'images={media["file_count"]}',
                f'status={media["status"]}',
            )

    print("\nMEDIA ERRORS")

    errors = 0

    for row in inventory["advertisements"]:

        if row["media"]["status"] in {
            "error",
            "partial",
        }:

            errors += 1

            print(
                json.dumps(
                    row,
                    indent=2,
                )
            )

    if errors == 0:
        print("No media resolution errors.")

    print(f"\nInventory saved: {output_path}")


if __name__ == "__main__":
    main()
