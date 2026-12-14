
import unittest

from engine.metrics import (
    safe_divide,
    percentage,
    calculate_ctr,
    calculate_cpc,
    calculate_cpm,
    calculate_cpo,
    calculate_conversion_rate,
    calculate_secondary_rate,
    meets_secondary_limit,
    calculate_net_contribution,
    calculate_signed_net_contribution,
    calculate_video_retention,
    calculate_video_dropoff,
    project_outcomes,
    round_metric,
)


class TestSafeArithmetic(unittest.TestCase):

    def test_normal_division(self):
        self.assertEqual(safe_divide(100, 20), 5)

    def test_zero_numerator(self):
        self.assertEqual(safe_divide(0, 20), 0)

    def test_zero_denominator(self):
        self.assertIsNone(safe_divide(100, 0))

    def test_missing_numerator(self):
        self.assertIsNone(safe_divide(None, 20))

    def test_missing_denominator(self):
        self.assertIsNone(safe_divide(100, None))

    def test_negative_denominator(self):
        self.assertIsNone(safe_divide(100, -5))

    def test_non_finite_values(self):
        self.assertIsNone(
            safe_divide(float("nan"), 10)
        )

        self.assertIsNone(
            safe_divide(100, float("inf"))
        )

    def test_percentage(self):
        self.assertEqual(percentage(25, 100), 25)


class TestMarketingMetrics(unittest.TestCase):

    def test_ctr(self):
        self.assertAlmostEqual(
            calculate_ctr(120, 4000), 3
        )

    def test_cpc(self):
        self.assertAlmostEqual(
            calculate_cpc(72, 120), 0.6
        )

    def test_cpm(self):
        self.assertAlmostEqual(
            calculate_cpm(72, 4000), 18
        )

    def test_cpo(self):
        self.assertAlmostEqual(
            calculate_cpo(72, 12), 6
        )

    def test_zero_outcomes(self):
        self.assertIsNone(
            calculate_cpo(100, 0)
        )

    def test_missing_outcomes(self):
        self.assertIsNone(
            calculate_cpo(100, None)
        )

    def test_zero_spend_with_outcomes(self):
        self.assertEqual(
            calculate_cpo(0, 10), 0
        )

    def test_conversion_rate(self):
        self.assertAlmostEqual(
            calculate_conversion_rate(12, 120),
            10,
        )

    def test_zero_impressions(self):
        self.assertIsNone(
            calculate_ctr(0, 0)
        )


class TestSecondaryMetrics(unittest.TestCase):

    def test_secondary_rate(self):
        self.assertAlmostEqual(
            calculate_secondary_rate(3, 25),
            12,
        )

    def test_confirmed_zero(self):
        self.assertEqual(
            calculate_secondary_rate(0, 25),
            0,
        )

    def test_pending_secondary(self):
        self.assertIsNone(
            calculate_secondary_rate(None, 25)
        )

    def test_invalid_numerator(self):
        self.assertIsNone(
            calculate_secondary_rate(30, 25)
        )

        self.assertIsNone(
            calculate_secondary_rate(-1, 25)
        )

    def test_zero_denominator(self):
        self.assertIsNone(
            calculate_secondary_rate(0, 0)
        )

    def test_upper_limit_pass(self):
        self.assertTrue(
            meets_secondary_limit(8, "<=", 10)
        )

    def test_upper_limit_fail(self):
        self.assertFalse(
            meets_secondary_limit(12, "<=", 10)
        )

    def test_lower_limit_pass(self):
        self.assertTrue(
            meets_secondary_limit(75, ">=", 70)
        )

    def test_lower_limit_fail(self):
        self.assertFalse(
            meets_secondary_limit(65, ">=", 70)
        )

    def test_inclusive_boundary(self):
        self.assertTrue(
            meets_secondary_limit(10, "<=", 10)
        )

        self.assertTrue(
            meets_secondary_limit(10, ">=", 10)
        )

    def test_exclusive_boundary(self):
        self.assertFalse(
            meets_secondary_limit(10, "<", 10)
        )

        self.assertFalse(
            meets_secondary_limit(10, ">", 10)
        )

    def test_equality_operator(self):
        self.assertTrue(
            meets_secondary_limit(10, "=", 10)
        )

        self.assertTrue(
            meets_secondary_limit(10, "==", 10)
        )

    def test_unknown_constraint_result(self):
        self.assertIsNone(
            meets_secondary_limit(None, "<=", 10)
        )

    def test_invalid_operator(self):
        with self.assertRaises(ValueError):
            meets_secondary_limit(10, "!=", 10)


class TestFinancialMetrics(unittest.TestCase):

    def test_standard_net_contribution(self):
        self.assertEqual(
            calculate_net_contribution(
                10, 100, 25, 5
            ),
            100,
        )

    def test_signed_net_contribution(self):
        self.assertEqual(
            calculate_signed_net_contribution(
                10, 100, 22
            ),
            120,
        )

    def test_negative_net_contribution(self):
        self.assertEqual(
            calculate_net_contribution(
                2, 100, 25, 5
            ),
            -60,
        )

    def test_zero_outcomes_net_loss(self):
        self.assertEqual(
            calculate_net_contribution(
                0, 100, 25, 5
            ),
            -100,
        )

    def test_missing_financial_terms(self):
        self.assertIsNone(
            calculate_net_contribution(
                10, 100, None, 5
            )
        )

    def test_missing_signed_contribution(self):
        self.assertIsNone(
            calculate_signed_net_contribution(
                10, 100, None
            )
        )


class TestVideoMetrics(unittest.TestCase):

    def test_video_retention(self):
        self.assertAlmostEqual(
            calculate_video_retention(100, 75),
            75,
        )

    def test_video_dropoff(self):
        self.assertAlmostEqual(
            calculate_video_dropoff(100, 75),
            25,
        )

    def test_complete_retention(self):
        self.assertEqual(
            calculate_video_retention(100, 100),
            100,
        )

    def test_complete_dropoff(self):
        self.assertEqual(
            calculate_video_dropoff(100, 0),
            100,
        )

    def test_invalid_playback_counts(self):
        self.assertIsNone(
            calculate_video_retention(100, 120)
        )

    def test_zero_starting_playbacks(self):
        self.assertIsNone(
            calculate_video_retention(0, 0)
        )


class TestProjectionAndRounding(unittest.TestCase):

    def test_projected_outcomes(self):
        self.assertAlmostEqual(
            project_outcomes(110, 6),
            18.333333333333332,
        )

    def test_zero_allocation(self):
        self.assertEqual(
            project_outcomes(0, 6), 0
        )

    def test_negative_allocation(self):
        self.assertIsNone(
            project_outcomes(-10, 6)
        )

    def test_unknown_historical_cpo(self):
        self.assertIsNone(
            project_outcomes(100, None)
        )

    def test_zero_historical_cpo(self):
        self.assertIsNone(
            project_outcomes(100, 0)
        )

    def test_metric_rounding(self):
        self.assertEqual(
            round_metric(3.14159265, 4),
            3.1416,
        )

    def test_missing_metric_rounding(self):
        self.assertIsNone(round_metric(None))

    def test_non_finite_metric_rounding(self):
        self.assertIsNone(
            round_metric(float("inf"))
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
