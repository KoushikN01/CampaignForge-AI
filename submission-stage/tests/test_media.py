
import unittest

from unittest.mock import patch

from tools.database import fetch_all

from tools.media import (
    split_media_paths,
    inspect_media_collection,
    inspect_media_file,
    build_media_inventory,
    get_ad_media,
)


class TestDatabaseQueryFormatting(unittest.TestCase):

    def test_select_followed_by_newline(self):

        rows = fetch_all(
            "ads",
            "SELECT\nCOUNT(*) AS total FROM ads",
        )

        self.assertGreater(
            rows[0]["total"],
            0,
        )

    def test_select_followed_by_tab(self):

        rows = fetch_all(
            "ads",
            "SELECT\t1 AS value",
        )

        self.assertEqual(
            rows[0]["value"],
            1,
        )

    def test_lowercase_select(self):

        rows = fetch_all(
            "ads",
            "select 1 AS value",
        )

        self.assertEqual(
            rows[0]["value"],
            1,
        )

    def test_empty_query_rejected(self):

        with self.assertRaises(ValueError):

            fetch_all(
                "ads",
                "",
            )

    def test_non_select_rejected(self):

        with self.assertRaises(ValueError):

            fetch_all(
                "ads",
                "DELETE FROM ads",
            )


class TestMediaPaths(unittest.TestCase):

    def test_empty_path(self):

        self.assertEqual(
            split_media_paths(""),
            [],
        )

    def test_single_path(self):

        self.assertEqual(
            split_media_paths("media/test.jpg"),
            ["media/test.jpg"],
        )

    def test_multiple_paths(self):

        self.assertEqual(
            split_media_paths(
                "media/one.jpg\nmedia/two.jpg"
            ),
            [
                "media/one.jpg",
                "media/two.jpg",
            ],
        )

    def test_windows_line_endings(self):

        self.assertEqual(
            split_media_paths(
                "media/one.jpg\r\nmedia/two.jpg"
            ),
            [
                "media/one.jpg",
                "media/two.jpg",
            ],
        )

    def test_blank_lines_ignored(self):

        self.assertEqual(
            split_media_paths(
                "\n media/one.jpg \n\n"
            ),
            ["media/one.jpg"],
        )

    def test_directory_traversal_rejected(self):

        result = inspect_media_file(
            "../outside.jpg"
        )

        self.assertEqual(
            result["status"],
            "error",
        )

    def test_missing_file(self):

        result = inspect_media_file(
            "media/nonexistent_test_file.jpg"
        )

        self.assertEqual(
            result["status"],
            "error",
        )


class TestMediaCollections(unittest.TestCase):

    def test_no_media_collection(self):

        result = inspect_media_collection("")

        self.assertEqual(
            result["status"],
            "no_media",
        )

        self.assertEqual(
            result["file_count"],
            0,
        )

    @patch("tools.media.inspect_media_file")
    def test_carousel_preserves_order(self, mock_inspect):

        def fake_inspect(path):

            return {
                "status": "available",
                "media_type": "image",
                "sha256": path,
            }

        mock_inspect.side_effect = fake_inspect

        result = inspect_media_collection(
            "first.jpg\nsecond.jpg"
        )

        self.assertEqual(
            result["collection_type"],
            "image_carousel",
        )

        self.assertEqual(
            result["files"][0]["position"],
            1,
        )

        self.assertEqual(
            result["files"][1]["position"],
            2,
        )

    @patch("tools.media.inspect_media_file")
    def test_partial_collection(self, mock_inspect):

        mock_inspect.side_effect = [
            {
                "status": "available",
                "media_type": "image",
                "sha256": "test-hash",
            },
            {
                "status": "error",
            },
        ]

        result = inspect_media_collection(
            "first.jpg\nmissing.jpg"
        )

        self.assertEqual(
            result["status"],
            "partial",
        )

        self.assertEqual(
            result["available_count"],
            1,
        )

        self.assertEqual(
            result["error_count"],
            1,
        )

        self.assertIsNone(
            result["collection_sha256"]
        )

    @patch("tools.media.inspect_media_file")
    def test_collection_hash_respects_order(
        self,
        mock_inspect,
    ):

        mock_inspect.side_effect = (
            lambda path: {
                "status": "available",
                "media_type": "image",
                "sha256": path,
            }
        )

        first = inspect_media_collection(
            "one.jpg\ntwo.jpg"
        )

        second = inspect_media_collection(
            "two.jpg\none.jpg"
        )

        self.assertNotEqual(
            first["collection_sha256"],
            second["collection_sha256"],
        )


class TestMediaIntegration(unittest.TestCase):

    def test_chagee_carousel(self):

        result = get_ad_media("ad_103")

        media = result["media"]

        self.assertEqual(
            media["status"],
            "available",
        )

        self.assertEqual(
            media["file_count"],
            3,
        )

    def test_dailyobjects_carousel(self):

        result = get_ad_media("ad_33")

        media = result["media"]

        self.assertEqual(
            media["status"],
            "available",
        )

        self.assertEqual(
            media["file_count"],
            8,
        )

    def test_complete_inventory(self):

        inventory = build_media_inventory()

        summary = inventory["summary"]

        self.assertEqual(
            summary["advertisements"],
            221,
        )

        self.assertEqual(
            summary["media_errors"],
            0,
        )

        self.assertEqual(
            summary["failed_file_references"],
            0,
        )

    def test_unknown_advertisement(self):

        with self.assertRaises(KeyError):

            get_ad_media(
                "nonexistent_advertisement"
            )


if __name__ == "__main__":
    unittest.main()
