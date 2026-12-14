import unittest

from agents.structured_agent import validate_enrichment


class TestCarouselEvidence(unittest.TestCase):

    def setUp(self):
        self.request = {
            "case_id": "test_case",
            "campaign_id": "test_campaign",
        }

        self.evidence = {
            "get_core_evidence": {
                "tool": "get_core_evidence",
                "data": {
                    "candidates": [
                        {
                            "ad_variant_id": "test_ad",
                            "media_path": (
                                "media/test/image_01.jpg\n"
                                "media/test/image_02.jpg\n"
                                "media/test/image_03.jpg"
                            ),
                        }
                    ]
                },
            }
        }

    def make_output(self, source_id):
        return {
            "creative_recommendations": [],
            "comparisons": [],
            "evidence_refs": [
                {
                    "source_id": source_id,
                    "detail": "Synthetic validation test",
                }
            ],
            "rationale": "Synthetic test rationale",
        }

    def test_first_carousel_image(self):
        validate_enrichment(
            self.make_output("media/test/image_01.jpg"),
            self.evidence,
            self.request,
        )

    def test_middle_carousel_image(self):
        validate_enrichment(
            self.make_output("media/test/image_02.jpg"),
            self.evidence,
            self.request,
        )

    def test_last_carousel_image(self):
        validate_enrichment(
            self.make_output("media/test/image_03.jpg"),
            self.evidence,
            self.request,
        )

    def test_unknown_image_rejected(self):
        with self.assertRaises(ValueError):
            validate_enrichment(
                self.make_output("media/test/fake.jpg"),
                self.evidence,
                self.request,
            )

    def test_partial_path_rejected(self):
        with self.assertRaises(ValueError):
            validate_enrichment(
                self.make_output("image_01.jpg"),
                self.evidence,
                self.request,
            )

    def test_existing_ad_identifier(self):
        validate_enrichment(
            self.make_output("test_ad"),
            self.evidence,
            self.request,
        )

    def test_unknown_tool_identifier_rejected(self):
        with self.assertRaises(ValueError):
            validate_enrichment(
                self.make_output("get_core_evidence"),
                self.evidence,
                self.request,
            )


if __name__ == "__main__":
    unittest.main()