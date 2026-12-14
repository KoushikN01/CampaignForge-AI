
import copy
import unittest

from agents.media_analyzer import (
    validate_cta_item,
    validate_visual_analysis,
    make_cache_key,
)


def valid_analysis():

    return {
        "summary": "Product demonstration",
        "visible_products": ["Product"],
        "visible_text": ["Learn more"],
        "brand_elements": [],
        "calls_to_action": [],
        "offers": [],
        "visual_elements": [],
        "opening_scene": None,
        "timeline": [],
        "audio_observations": [],
        "uncertainties": [],
    }


class TestCTAValidation(unittest.TestCase):

    def test_string_cta(self):

        validate_cta_item("Learn more")

    def test_structured_cta(self):

        validate_cta_item({
            "text": "Order ahead",
            "timestamp": "00:02",
        })

    def test_numeric_timestamp(self):

        validate_cta_item({
            "text": "Order ahead",
            "timestamp": 2.5,
        })

    def test_timestamp_seconds(self):

        validate_cta_item({
            "text": "Order ahead",
            "timestamp_seconds": 2,
        })

    def test_missing_text(self):

        with self.assertRaises(ValueError):

            validate_cta_item({
                "timestamp": "00:02",
            })

    def test_empty_text(self):

        with self.assertRaises(ValueError):

            validate_cta_item("")

    def test_negative_timestamp(self):

        with self.assertRaises(ValueError):

            validate_cta_item({
                "text": "Order ahead",
                "timestamp": -1,
            })

    def test_invalid_timestamp(self):

        with self.assertRaises(ValueError):

            validate_cta_item({
                "text": "Order ahead",
                "timestamp": "00:99",
            })

    def test_boolean_timestamp(self):

        with self.assertRaises(ValueError):

            validate_cta_item({
                "text": "Order ahead",
                "timestamp": True,
            })

    def test_nan_timestamp(self):

        with self.assertRaises(ValueError):

            validate_cta_item({
                "text": "Order ahead",
                "timestamp_seconds": float("nan"),
            })


class TestVisualAnalysis(unittest.TestCase):

    def test_valid_image(self):

        analysis = valid_analysis()

        self.assertEqual(
            validate_visual_analysis(
                analysis,
                "image",
            ),
            analysis,
        )

    def test_structured_video_cta(self):

        analysis = valid_analysis()

        analysis["calls_to_action"] = [
            {
                "text": "Order ahead",
                "timestamp": "00:02",
            },
            {
                "text": "Download the app",
                "timestamp": "00:08",
            },
        ]

        analysis["opening_scene"] = (
            "Product demonstration"
        )

        analysis["timeline"] = [
            {
                "start_seconds": 2,
                "end_seconds": 4,
                "observation": "Phone interface",
            }
        ]

        original = copy.deepcopy(analysis)

        result = validate_visual_analysis(
            analysis,
            "video",
        )

        self.assertEqual(result, original)

    def test_image_with_timeline(self):

        analysis = valid_analysis()

        analysis["timeline"] = [
            {
                "start_seconds": 0,
                "end_seconds": 2,
                "observation": "Product",
            }
        ]

        with self.assertRaises(ValueError):

            validate_visual_analysis(
                analysis,
                "image",
            )

    def test_reversed_timeline(self):

        analysis = valid_analysis()

        analysis["timeline"] = [
            {
                "start_seconds": 5,
                "end_seconds": 2,
                "observation": "Product",
            }
        ]

        with self.assertRaises(ValueError):

            validate_visual_analysis(
                analysis,
                "video",
            )

    def test_missing_summary(self):

        analysis = valid_analysis()

        analysis["summary"] = ""

        with self.assertRaises(ValueError):

            validate_visual_analysis(
                analysis,
                "image",
            )

    def test_invalid_list_item(self):

        analysis = valid_analysis()

        analysis["visible_products"] = [
            {"unknown": "value"}
        ]

        with self.assertRaises(ValueError):

            validate_visual_analysis(
                analysis,
                "image",
            )


class TestMediaCacheKey(unittest.TestCase):

    def test_stable_cache_key(self):

        first = make_cache_key(
            "hash1", "model1", "prompt1", "image/jpeg"
        )

        second = make_cache_key(
            "hash1", "model1", "prompt1", "image/jpeg"
        )

        self.assertEqual(first, second)

    def test_model_change(self):

        self.assertNotEqual(
            make_cache_key(
                "hash1", "model1", "prompt1", "image/jpeg"
            ),
            make_cache_key(
                "hash1", "model2", "prompt1", "image/jpeg"
            ),
        )

    def test_prompt_change(self):

        self.assertNotEqual(
            make_cache_key(
                "hash1", "model1", "prompt1", "image/jpeg"
            ),
            make_cache_key(
                "hash1", "model1", "prompt2", "image/jpeg"
            ),
        )

    def test_content_change(self):

        self.assertNotEqual(
            make_cache_key(
                "hash1", "model1", "prompt1", "image/jpeg"
            ),
            make_cache_key(
                "hash2", "model1", "prompt1", "image/jpeg"
            ),
        )


if __name__ == "__main__":
    unittest.main()
