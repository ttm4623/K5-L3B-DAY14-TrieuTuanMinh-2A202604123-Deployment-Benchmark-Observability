import unittest
from unittest.mock import patch

from fastapi import HTTPException

from cost_guard import CostGuard


class CostGuardTests(unittest.TestCase):
    def test_blocks_request_that_would_exceed_user_budget(self):
        guard = CostGuard(daily_budget_usd=0.001, global_daily_budget_usd=1.0)
        guard.record_usage("student", input_tokens=2000, output_tokens=0)

        with self.assertRaises(HTTPException) as error:
            guard.check_budget("student", estimated_cost_usd=0.0008)

        self.assertEqual(error.exception.status_code, 402)

    def test_blocks_request_that_would_exceed_global_budget(self):
        guard = CostGuard(daily_budget_usd=1.0, global_daily_budget_usd=0.001)
        guard.record_usage("student", input_tokens=1000, output_tokens=0)

        with self.assertRaises(HTTPException) as error:
            guard.check_budget("another-user", estimated_cost_usd=0.0009)

        self.assertEqual(error.exception.status_code, 503)

    def test_global_spend_resets_on_new_utc_day(self):
        guard = CostGuard()
        guard._global_today = "2000-01-01"
        guard._global_cost = 5.0

        with patch("cost_guard._utc_today", return_value="2000-01-02"):
            guard.check_budget("student", estimated_cost_usd=0.0001)

        self.assertEqual(guard._global_cost, 0.0)


if __name__ == "__main__":
    unittest.main()
