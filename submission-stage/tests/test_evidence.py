
import unittest

from tools.requests import load_requests
from tools.briefs import validate_briefs
from tools.evidence import (
    latest_reports,
    resolve_outcomes,
    resolve_secondary,
    resolve_limits,
    get_outcome_status,
    get_secondary_status,
    get_resolved_evidence,
)


class TestDatasetFoundation(unittest.TestCase):

    def test_scored_request_count(self):
        self.assertEqual(len(load_requests()), 500)

    def test_sample_request_count(self):
        self.assertEqual(
            len(load_requests(sample=True)), 37
        )

    def test_campaign_briefs(self):
        report = validate_briefs()

        self.assertTrue(report["valid"])
        self.assertEqual(report["available"], 30)


class TestReportResolution(unittest.TestCase):

    def test_latest_report_before_cutoff(self):
        rows = [
            {
                "delivery_id": "d1",
                "event": "order",
                "reported_on": "2026-01-01",
                "count": 10,
            },
            {
                "delivery_id": "d1",
                "event": "order",
                "reported_on": "2026-01-03",
                "count": 15,
            },
            {
                "delivery_id": "d1",
                "event": "order",
                "reported_on": "2026-01-05",
                "count": 20,
            },
        ]

        result = resolve_outcomes(
            rows, "2026-01-04"
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["count"], 15)

    def test_reconciled_outcome_can_decrease(self):
        rows = [
            {
                "delivery_id": "d1",
                "event": "order",
                "reported_on": "2026-01-01",
                "count": 90,
            },
            {
                "delivery_id": "d1",
                "event": "order",
                "reported_on": "2026-01-03",
                "count": 83,
            },
        ]

        result = resolve_outcomes(
            rows, "2026-01-04"
        )

        self.assertEqual(result[0]["count"], 83)

    def test_future_report_excluded(self):
        rows = [
            {
                "delivery_id": "d1",
                "event": "order",
                "reported_on": "2026-01-10",
                "count": 20,
            }
        ]

        result = resolve_outcomes(
            rows, "2026-01-05"
        )

        self.assertEqual(result, [])

    def test_separate_events_preserved(self):
        rows = [
            {
                "delivery_id": "d1",
                "event": "click",
                "reported_on": "2026-01-01",
                "count": 100,
            },
            {
                "delivery_id": "d1",
                "event": "order",
                "reported_on": "2026-01-01",
                "count": 10,
            },
        ]

        result = resolve_outcomes(
            rows, "2026-01-02"
        )

        self.assertEqual(len(result), 2)

    def test_empty_report_collection(self):
        result = latest_reports(
            [],
            ("delivery_id",),
            "2026-01-01",
        )

        self.assertEqual(result, [])

    def test_secondary_windows_preserved(self):
        rows = [
            {
                "delivery_id": "d1",
                "metric": "return_rate",
                "window_days": 7,
                "reported_on": "2026-01-01",
                "numerator": 1,
                "denominator": 20,
            },
            {
                "delivery_id": "d1",
                "metric": "return_rate",
                "window_days": 14,
                "reported_on": "2026-01-08",
                "numerator": 2,
                "denominator": 20,
            },
        ]

        result = resolve_secondary(
            rows, "2026-01-10"
        )

        self.assertEqual(len(result), 2)


class TestMissingValues(unittest.TestCase):

    def test_confirmed_zero_outcomes(self):
        report = {
            "count": 0,
            "settles_on": None,
        }

        self.assertEqual(
            get_outcome_status(report),
            "confirmed",
        )

    def test_pending_outcomes(self):
        report = {
            "count": None,
            "settles_on": "2026-01-10",
        }

        self.assertEqual(
            get_outcome_status(report),
            "pending",
        )

    def test_missing_outcomes(self):
        self.assertEqual(
            get_outcome_status(None),
            "unavailable",
        )

    def test_null_without_settlement(self):
        report = {
            "count": None,
            "settles_on": None,
        }

        self.assertEqual(
            get_outcome_status(report),
            "unavailable",
        )

    def test_confirmed_zero_secondary(self):
        report = {
            "numerator": 0,
            "denominator": 25,
            "settles_on": None,
        }

        self.assertEqual(
            get_secondary_status(report),
            "confirmed",
        )

    def test_pending_secondary(self):
        report = {
            "numerator": None,
            "denominator": 25,
            "settles_on": "2026-01-10",
        }

        self.assertEqual(
            get_secondary_status(report),
            "pending",
        )

    def test_zero_denominator(self):
        report = {
            "numerator": 0,
            "denominator": 0,
            "settles_on": None,
        }

        self.assertEqual(
            get_secondary_status(report),
            "unavailable",
        )


class TestSpendingLimits(unittest.TestCase):

    def setUp(self):
        self.rows = [
            {
                "limit_id": "l1",
                "scope_id": "s1",
                "ad_id": "a1",
                "max_spend_usd": 100,
                "effective_on": "2026-01-01",
                "reported_on": "2026-01-01",
            },
            {
                "limit_id": "l2",
                "scope_id": "s1",
                "ad_id": "a1",
                "max_spend_usd": 50,
                "effective_on": "2026-01-03",
                "reported_on": "2026-01-03",
            },
            {
                "limit_id": "l3",
                "scope_id": "s1",
                "ad_id": "a1",
                "max_spend_usd": 200,
                "effective_on": "2026-01-10",
                "reported_on": "2026-01-03",
            },
        ]

    def test_current_limit(self):
        result = resolve_limits(
            self.rows, "2026-01-05"
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0]["max_spend_usd"], 50
        )

    def test_future_limit_not_active(self):
        result = resolve_limits(
            self.rows, "2026-01-05"
        )

        self.assertNotEqual(
            result[0]["limit_id"], "l3"
        )

    def test_future_limit_known_at_cutoff(self):
        result = resolve_limits(
            self.rows,
            as_of="2026-01-05",
            effective_date="2026-01-10",
        )

        self.assertEqual(
            result[0]["max_spend_usd"], 200
        )

    def test_future_publication_excluded(self):
        result = resolve_limits(
            self.rows,
            as_of="2026-01-02",
            effective_date="2026-01-10",
        )

        self.assertEqual(
            result[0]["max_spend_usd"], 100
        )


class TestDatasetIntegration(unittest.TestCase):

    def test_sample_case_retrieval(self):
        evidence = get_resolved_evidence(
            "case_01", sample=True
        )

        self.assertEqual(
            evidence["request"]["budget_usd"],
            180,
        )

        self.assertEqual(
            len(evidence["scopes"]), 2
        )

        self.assertEqual(
            len(evidence["deliveries"]), 4
        )

    def test_sample_pending_secondary(self):
        evidence = get_resolved_evidence(
            "case_01", sample=True
        )

        pending = [
            row
            for row in evidence["resolved_secondary"]
            if row["status"] == "pending"
        ]

        self.assertGreater(len(pending), 0)

    def test_future_limit_after_deadline(self):
        evidence = get_resolved_evidence(
            "case_62"
        )

        self.assertEqual(
            len(evidence["limits_effective_after_deadline"]),
            1,
        )

        active_ids = {
            row["limit_id"]
            for row in evidence["active_ad_limits"]
        }

        future_ids = {
            row["limit_id"]
            for row in evidence["limits_effective_after_deadline"]
        }

        self.assertTrue(
            active_ids.isdisjoint(future_ids)
        )

    def test_peer_evidence_separated(self):
        evidence = get_resolved_evidence(
            "case_33", sample=True
        )

        peers = evidence["peer_evidence"]

        self.assertGreater(
            len(peers["deliveries"]), 0
        )

        self.assertTrue(all(
            row["ad_source"] == "peer"
            for row in peers["ads"]
        ))

        client_delivery_ids = {
            row["delivery_id"]
            for row in evidence["deliveries"]
        }

        peer_delivery_ids = {
            row["delivery_id"]
            for row in peers["deliveries"]
        }

        self.assertTrue(
            client_delivery_ids.isdisjoint(
                peer_delivery_ids
            )
        )

    def test_cross_scope_comparison(self):
        evidence = get_resolved_evidence(
            "case_219"
        )

        self.assertEqual(
            len(evidence["comparisons"]), 1
        )

        comparison = evidence["comparisons"][0]

        self.assertEqual(
            comparison["arm_count"], 2
        )

        delivery_ids = {
            record["delivery_id"]
            for records in comparison["arms"].values()
            for record in records
        }

        self.assertEqual(len(delivery_ids), 3)

        scopes = {
            row["scope_id"]
            for row in evidence["deliveries"]
            if row["delivery_id"] in delivery_ids
        }

        self.assertEqual(len(scopes), 2)

    def test_no_future_reports(self):
        evidence = get_resolved_evidence(
            "case_36"
        )

        cutoff = evidence["request"]["as_of"]

        for group in (
            "resolved_outcomes",
            "resolved_secondary",
            "known_ad_limits",
        ):
            for row in evidence[group]:
                self.assertLessEqual(
                    row["reported_on"],
                    cutoff,
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
