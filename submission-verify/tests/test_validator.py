
import unittest

from copy import deepcopy

from engine.performance import get_case_performance
from engine.optimizer import get_case_optimization
from engine.validator import validate_allocations


class TestAllocationValidator(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.performance = get_case_performance(
            "case_01",
            sample=True,
        )

        cls.decision = get_case_optimization(
            "case_01",
            sample=True,
        )

    def validate(self, decision):

        return validate_allocations(
            self.performance,
            decision,
        )

    def test_valid_optimizer_decision(self):

        result = self.validate(
            deepcopy(self.decision)
        )

        self.assertTrue(result["valid"])

    def test_original_llm_allocation_rejected(self):

        decision = {
            "allocations": [
                {
                    "ad_variant_id": "ad_13",
                    "scope": {
                        "scope_id": "scope_29",
                    },
                    "allocation_usd": 180,
                }
            ],
            "unallocated_budget_usd": 0,
        }

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_negative_allocation(self):

        decision = deepcopy(self.decision)

        decision["allocations"][0][
            "allocation_usd"
        ] = -10

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_duplicate_allocation(self):

        decision = deepcopy(self.decision)

        decision["allocations"].append(
            deepcopy(decision["allocations"][0])
        )

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_unknown_advertisement(self):

        decision = deepcopy(self.decision)

        decision["allocations"][0][
            "ad_variant_id"
        ] = "unknown_ad"

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_incorrect_unallocated_budget(self):

        decision = deepcopy(self.decision)

        decision["unallocated_budget_usd"] = 0

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_blocked_candidate(self):

        decision = {
            "allocations": [
                {
                    "ad_variant_id": "ad_13",
                    "scope": {
                        "scope_id": "scope_110",
                    },
                    "allocation_usd": 50,
                }
            ],
            "unallocated_budget_usd": 130,
        }

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_pending_candidate(self):

        decision = {
            "allocations": [
                {
                    "ad_variant_id": "ad_12",
                    "scope": {
                        "scope_id": "scope_29",
                    },
                    "allocation_usd": 50,
                }
            ],
            "unallocated_budget_usd": 130,
        }

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_non_finite_allocation(self):

        decision = deepcopy(self.decision)

        decision["allocations"][0][
            "allocation_usd"
        ] = float("nan")

        self.assertFalse(
            self.validate(decision)["valid"]
        )

    def test_fractional_cent_allocation(self):

        decision = deepcopy(self.decision)

        decision["allocations"][0][
            "allocation_usd"
        ] = 10.123

        self.assertFalse(
            self.validate(decision)["valid"]
        )


if __name__ == "__main__":
    unittest.main()
