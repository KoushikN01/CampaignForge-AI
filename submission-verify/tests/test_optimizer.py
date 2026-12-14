import unittest

from engine.optimizer import (
    to_cents,
    from_cents,
    get_case_optimization,
)

from engine.performance import get_case_performance


class TestMoneyConversion(unittest.TestCase):

    def test_whole_amount(self):
        self.assertEqual(to_cents(180), 18000)

    def test_decimal_amount(self):
        self.assertEqual(to_cents(55.25), 5525)

    def test_round_down(self):
        self.assertEqual(to_cents(55.259), 5525)

    def test_zero(self):
        self.assertEqual(to_cents(0), 0)

    def test_none(self):
        self.assertIsNone(to_cents(None))

    def test_negative(self):
        with self.assertRaises(ValueError):
            to_cents(-1)

    def test_reverse_conversion(self):
        self.assertEqual(from_cents(5525), 55.25)


class TestBudgetOptimizer(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.case01 = get_case_optimization(
            "case_01",
            sample=True,
        )

        cls.case34 = get_case_optimization(
            "case_34",
            sample=True,
        )

        cls.case62 = get_case_optimization(
            "case_62"
        )

        cls.case36 = get_case_optimization(
            "case_36"
        )

        cls.case36_performance = get_case_performance(
            "case_36"
        )

    def test_case01_total_allocation(self):

        self.assertEqual(
            self.case01["allocated_budget_usd"],
            165.0,
        )

    def test_case01_unallocated(self):

        self.assertEqual(
            self.case01["unallocated_budget_usd"],
            15.0,
        )

    def test_case01_correct_allocations(self):

        actual = {
            (
                row["ad_variant_id"],
                row["scope"]["scope_id"],
            ): row["allocation_usd"]

            for row in self.case01["allocations"]
        }

        expected = {
            ("ad_13", "scope_29"): 110.0,
            ("ad_12", "scope_110"): 55.0,
        }

        self.assertEqual(actual, expected)

    def test_case01_budget_reconciliation(self):

        self.assertEqual(
            self.case01["allocated_budget_usd"]
            + self.case01["unallocated_budget_usd"],
            self.case01["budget_usd"],
        )

    def test_case01_excludes_failed_constraint(self):

        actual = {
            (
                row["ad_variant_id"],
                row["scope"]["scope_id"],
            )

            for row in self.case01["allocations"]
        }

        self.assertNotIn(
            ("ad_13", "scope_110"),
            actual,
        )

    def test_case01_excludes_pending_secondary(self):

        actual = {
            (
                row["ad_variant_id"],
                row["scope"]["scope_id"],
            )

            for row in self.case01["allocations"]
        }

        self.assertNotIn(
            ("ad_12", "scope_29"),
            actual,
        )

    def test_zero_budget(self):

        self.assertEqual(
            self.case34["allocations"],
            [],
        )

        self.assertEqual(
            self.case34["allocated_budget_usd"],
            0.0,
        )

        self.assertEqual(
            self.case34["unallocated_budget_usd"],
            0.0,
        )

    def test_zero_capacity_excluded(self):

        allocated_ads = {
            row["ad_variant_id"]
            for row in self.case62["allocations"]
        }

        self.assertNotIn(
            "ad_135",
            allocated_ads,
        )

    def test_case62_spending_ceiling(self):

        self.assertLessEqual(
            self.case62["allocated_budget_usd"],
            62.0,
        )

    def test_signed_financial_terms_resolved(self):

        advertisements = {
            row["ad_variant_id"]: row

            for row in
            self.case36_performance["advertisements"]

            if row["client_ad"]
        }

        expected_terms = {
            "ad_09": 22.0,
            "ad_11": 25.0,
        }

        for ad_id, expected_value in expected_terms.items():

            with self.subTest(ad_id=ad_id):

                self.assertIn(ad_id, advertisements)

                advertisement = advertisements[ad_id]

                financial = advertisement.get("financial")

                self.assertIsNotNone(financial)

                self.assertEqual(
                    financial["mode"],
                    "signed_unit_contribution",
                )

                self.assertAlmostEqual(
                    financial["unit_contribution_usd"],
                    expected_value,
                    places=6,
                )

                self.assertIsNotNone(
                    advertisement["net_contribution_usd"]
                )

    def test_signed_net_contribution_calculation(self):

        for advertisement in (
            self.case36_performance["advertisements"]
        ):

            if advertisement["ad_variant_id"] not in {
                "ad_09",
                "ad_11",
            }:
                continue

            with self.subTest(
                ad_id=advertisement["ad_variant_id"]
            ):

                financial = advertisement.get("financial")

                self.assertIsNotNone(financial)

                outcomes = advertisement["outcome"][
                    "confirmed_outcomes"
                ]

                spend = advertisement["spend_usd"]

                unit_contribution = financial[
                    "unit_contribution_usd"
                ]

                expected_net = (
                    outcomes * unit_contribution
                ) - spend

                self.assertAlmostEqual(
                    advertisement["net_contribution_usd"],
                    expected_net,
                    places=6,
                )

    def test_case36_positive_allocation(self):

        self.assertGreater(
            self.case36["allocated_budget_usd"],
            0.0,
        )

        self.assertLessEqual(
            self.case36["allocated_budget_usd"],
            self.case36["budget_usd"],
        )

    def test_no_negative_allocations(self):

        for result in [
            self.case01,
            self.case34,
            self.case62,
            self.case36,
        ]:

            for row in result["allocations"]:

                self.assertGreater(
                    row["allocation_usd"],
                    0,
                )

    def test_budget_reconciliation_all_cases(self):

        for result in [
            self.case01,
            self.case34,
            self.case62,
            self.case36,
        ]:

            with self.subTest(case_id=result["case_id"]):

                self.assertEqual(
                    to_cents(
                        result["allocated_budget_usd"]
                    )
                    + to_cents(
                        result["unallocated_budget_usd"]
                    ),
                    to_cents(result["budget_usd"]),
                )


if __name__ == "__main__":
    unittest.main()