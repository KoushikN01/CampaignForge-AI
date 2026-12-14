import unittest

from engine.financial import (
    resolve_financial_terms,
    calculate_financial_metrics,
)

from engine.optimizer import get_case_optimization


class TestFinancialCalculations(unittest.TestCase):

    def setUp(self):

        self.request = {
            "case_id": "synthetic_test",
            "question": "Use the stated retained-order value.",
            "as_of": "2026-06-10",
            "objective": "net_value",
            "budget_usd": 100,
            "outcome_value_usd": 20,
            "incentive_cost_usd": None,
        }

        self.ad = {
            "ad_variant_id": "ad_1",
            "scope_id": "scope_1",
            "spend_usd": 100,
            "outcome": {
                "status": "confirmed",
                "confirmed_outcomes": 10,
            },
        }

    def test_standard_contribution(self):

        result = calculate_financial_metrics(
            self.request,
            self.ad,
        )

        self.assertEqual(
            result["historical_net_contribution_usd"],
            100,
        )

    def test_missing_incentive_preserved(self):

        terms = resolve_financial_terms(
            self.request,
            self.ad,
        )

        self.assertIsNone(
            terms["incentive_cost_usd"]
        )

    def test_explicit_incentive(self):

        self.request["incentive_cost_usd"] = 2

        result = calculate_financial_metrics(
            self.request,
            self.ad,
        )

        self.assertEqual(
            result["historical_net_contribution_usd"],
            80,
        )

    def test_contribution_per_dollar(self):

        result = calculate_financial_metrics(
            self.request,
            self.ad,
        )

        self.assertEqual(
            result["net_contribution_per_dollar"],
            1,
        )

    def test_order_reversal(self):

        result = calculate_financial_metrics(
            self.request,
            self.ad,
        )

        self.assertEqual(
            result["net_after_one_reversal_usd"],
            80,
        )

    def test_pending_outcomes(self):

        self.ad["outcome"]["status"] = "pending"

        self.assertIsNone(
            calculate_financial_metrics(
                self.request,
                self.ad,
            )
        )

    def test_signed_contribution(self):

        self.request["question"] = (
            "The signed contribution terms published "
            "and effective on 2026-06-09 are "
            "$22 per qualifying unit for ad_1 "
            "and $25 for ad_2. These amounts "
            "already reflect returns and offer credits."
        )

        terms = resolve_financial_terms(
            self.request,
            self.ad,
        )

        self.assertEqual(
            terms["unit_contribution_usd"],
            22,
        )

    def test_future_signed_terms_rejected(self):

        self.request["question"] = (
            "The signed contribution terms published "
            "and effective on 2026-06-11 are "
            "$22 per qualifying unit for ad_1. "
            "These amounts already reflect returns "
            "and offer credits."
        )

        self.assertIsNone(
            resolve_financial_terms(
                self.request,
                self.ad,
            )
        )

    def test_exclusive_reservation(self):

        self.request["question"] = (
            "The reservations are full-budget alternatives."
        )

        self.request["incentive_cost_usd"] = 2

        self.ad["spend_usd"] = 80

        self.ad["active_limit"] = {
            "limit_id": "synthetic_limit",
            "ad_id": "ad_1",
            "scope_id": "scope_1",
            "reported_on": "2026-06-09",
            "effective_on": "2026-06-09",
            "reason": (
                "Signed account finance terms for this "
                "full $100 booking. Contribution is "
                "$12 per qualifying order, after "
                "merchandise and fulfillment costs "
                "and before the per-order incentive."
            ),
        }

        result = calculate_financial_metrics(
            self.request,
            self.ad,
        )

        self.assertEqual(
            result["projected_whole_outcomes"],
            12,
        )

        self.assertEqual(
            result["projected_net_contribution_usd"],
            20,
        )

        self.assertIsNone(
            result["historical_net_contribution_usd"]
        )


class TestFinancialIntegration(unittest.TestCase):

    def test_sample_case12(self):

        result = get_case_optimization(
            "case_12",
            sample=True,
        )

        self.assertEqual(
            result["allocated_budget_usd"],
            125,
        )

    def test_sample_case27(self):

        result = get_case_optimization(
            "case_27",
            sample=True,
        )

        self.assertEqual(
            result["allocated_budget_usd"],
            170,
        )

    def test_exclusive_booking(self):

        result = get_case_optimization("case_59")

        self.assertLessEqual(
            len(result["allocations"]),
            1,
        )

        if result["allocations"]:

            self.assertEqual(
                result["allocated_budget_usd"],
                result["budget_usd"],
            )


if __name__ == "__main__":
    unittest.main()