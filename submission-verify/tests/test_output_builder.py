
import csv
import json
import tempfile
import unittest

from pathlib import Path

from engine.output_builder import (
    OUTPUT_COLUMNS,
    JSON_COLUMNS,
    clean_number,
    build_primary_metric,
    get_case_output,
    serialize_output_row,
    write_output_csv,
)


class TestNumberSerialization(unittest.TestCase):

    def test_missing_value(self):

        self.assertIsNone(
            clean_number(None)
        )

    def test_confirmed_zero(self):

        self.assertEqual(
            clean_number(0), 0
        )

    def test_decimal(self):

        self.assertEqual(
            clean_number(3.333333),
            3.3333,
        )

    def test_nan_rejected(self):

        with self.assertRaises(ValueError):

            clean_number(float("nan"))

    def test_infinity_rejected(self):

        with self.assertRaises(ValueError):

            clean_number(float("inf"))

    def test_boolean_rejected(self):

        with self.assertRaises(ValueError):

            clean_number(True)


class TestPrimaryMetrics(unittest.TestCase):

    def test_cost_per_outcome(self):

        result = build_primary_metric(
            {
                "objective":
                    "cost_per_outcome",
            },
            {
                "outcome": {
                    "status": "confirmed",
                },
                "cpo_usd": 6,
            },
        )

        self.assertEqual(result["value"], 6)

        self.assertEqual(
            result["status"], "confirmed"
        )

    def test_confirmed_outcomes(self):

        result = build_primary_metric(
            {
                "objective":
                    "max_confirmed_outcomes",
            },
            {
                "outcome": {
                    "status": "confirmed",
                    "confirmed_outcomes": 15,
                },
            },
        )

        self.assertEqual(result["value"], 15)

        self.assertEqual(
            result["unit"], "count"
        )

    def test_pending_outcomes(self):

        result = build_primary_metric(
            {
                "objective":
                    "cost_per_outcome",
            },
            {
                "outcome": {
                    "status": "pending",
                },
                "cpo_usd": None,
            },
        )

        self.assertIsNone(result["value"])

        self.assertEqual(
            result["status"], "pending"
        )

    def test_undefined_cpo(self):

        result = build_primary_metric(
            {
                "objective":
                    "cost_per_outcome",
            },
            {
                "outcome": {
                    "status": "confirmed",
                },
                "cpo_usd": None,
            },
        )

        self.assertIsNone(result["value"])

        self.assertEqual(
            result["status"], "unavailable"
        )

    def test_historical_net_value(self):

        result = build_primary_metric(
            {"objective": "net_value"},
            {
                "outcome": {
                    "status": "confirmed",
                },
                "financial": {
                    "mode": "standard",
                    "historical_net_contribution_usd":
                        250,
                },
            },
        )

        self.assertEqual(
            result["value"], 250
        )

        self.assertEqual(
            result["status"], "confirmed"
        )

    def test_projected_reservation(self):

        result = build_primary_metric(
            {"objective": "net_value"},
            {
                "outcome": {
                    "status": "confirmed",
                },
                "financial": {
                    "mode": "exclusive_reservation",
                    "projected_net_contribution_usd":
                        -35.25,
                },
            },
        )

        self.assertEqual(
            result["value"], -35.25
        )

        self.assertEqual(
            result["status"], "projected"
        )


class TestCaseOutput(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.row = get_case_output(
            "case_01",
            sample=True,
        )

    def test_output_columns(self):

        self.assertEqual(
            list(self.row),
            OUTPUT_COLUMNS,
        )

    def test_allocations(self):

        allocations = {
            (
                row["ad_variant_id"],
                row["scope"]["scope_id"],
            ): row["allocation_usd"]

            for row in self.row[
                "allocations_json"
            ]
        }

        self.assertEqual(
            allocations,
            {
                ("ad_12", "scope_110"): 55,
                ("ad_13", "scope_29"): 110,
            },
        )

    def test_unallocated_budget(self):

        self.assertEqual(
            self.row["unallocated_budget_usd"],
            15,
        )

    def test_decision_metrics(self):

        self.assertEqual(
            len(
                self.row[
                    "decision_metrics_json"
                ]
            ),
            4,
        )

    def test_pending_secondary(self):

        metrics = self.row[
            "decision_metrics_json"
        ]

        target = next(
            row
            for row in metrics
            if row["ad_variant_id"] == "ad_12"
            and row["scope"]["scope_id"]
            == "scope_29"
        )

        secondary = target["secondary"]

        self.assertEqual(
            secondary["status"],
            "pending",
        )

        self.assertIsNone(
            secondary["value"]
        )

        self.assertIsNone(
            secondary["meets_limit"]
        )

    def test_evidence_identifiers(self):

        source_ids = {
            row["source_id"]
            for row in self.row[
                "evidence_refs_json"
            ]
        }

        self.assertIn(
            "case_01", source_ids
        )

        self.assertIn(
            "ad-limit_01", source_ids
        )

        self.assertIn(
            "secondary-report_04",
            source_ids,
        )

    def test_json_serialization(self):

        serialized = serialize_output_row(
            self.row
        )

        for column in JSON_COLUMNS:

            self.assertIsInstance(
                json.loads(
                    serialized[column]
                ),
                list,
            )

    def test_csv_export(self):

        with tempfile.TemporaryDirectory() as folder:

            path = Path(folder) / "output.csv"

            result = write_output_csv(
                [self.row],
                path,
            )

            self.assertEqual(
                result["row_count"], 1
            )

            with path.open(
                encoding="utf-8",
                newline="",
            ) as handle:

                reader = csv.DictReader(handle)

                self.assertEqual(
                    reader.fieldnames,
                    OUTPUT_COLUMNS,
                )

                rows = list(reader)

            self.assertEqual(len(rows), 1)

            self.assertEqual(
                rows[0]["case_id"],
                "case_01",
            )

    def test_duplicate_case_rejected(self):

        with tempfile.TemporaryDirectory() as folder:

            path = Path(folder) / "output.csv"

            with self.assertRaises(ValueError):

                write_output_csv(
                    [self.row, self.row],
                    path,
                )


if __name__ == "__main__":
    unittest.main()
