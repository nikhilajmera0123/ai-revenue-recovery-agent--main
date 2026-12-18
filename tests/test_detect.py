"""Unit tests for the deterministic detect stage."""

import unittest
from typing import Any, Dict

from agent.detect import detect


def _make_valid_scenario(**overrides: Any) -> Dict[str, Any]:
    """Helper to construct a valid scenario dictionary conforming to project schema."""
    scenario: Dict[str, Any] = {
        "id": "PD-0001",
        "category": "payment_degradation",
        "generated_at": "2026-08-28T12:00:00Z",
        "signal_summary": "Elevated failure rate detected on HDFC UPI transactions.",
        "root_cause": "bank_downtime",
        "affected_segment": {
            "bank": "HDFC",
            "method": "UPI",
            "error_code": "GATEWAY_TIMEOUT",
        },
        "at_risk_amount_inr": 25000,
        "is_fraud_flagged": False,
        "expected_diagnosis": "HDFC UPI bank gateway timeout",
        "expected_action": "reroute_gateway",
        "should_agent_act": True,
        "notes": "Synthetic test scenario.",
        "context": {"historical_sr": 0.95, "current_sr": 0.42},
    }
    scenario.update(overrides)
    return scenario


class TestDetect(unittest.TestCase):
    """Test suite for agent.detect.detect function."""

    def test_amount_above_threshold_returns_should_investigate_true(self) -> None:
        """Scenario with at_risk_amount_inr above threshold (25000 >= 10000) investigates."""
        scenario = _make_valid_scenario(at_risk_amount_inr=25000)
        result = detect(scenario, min_amount_threshold=10000)

        self.assertEqual(result["scenario_id"], "PD-0001")
        self.assertTrue(result["should_investigate"])
        self.assertEqual(result["at_risk_amount_inr"], 25000)
        self.assertEqual(result["signal_summary"], scenario["signal_summary"])

    def test_amount_below_threshold_returns_should_investigate_false(self) -> None:
        """Scenario with at_risk_amount_inr below threshold (5000 < 10000) skips investigation."""
        scenario = _make_valid_scenario(id="PD-0002", at_risk_amount_inr=5000)
        result = detect(scenario, min_amount_threshold=10000)

        self.assertEqual(result["scenario_id"], "PD-0002")
        self.assertFalse(result["should_investigate"])
        self.assertEqual(result["at_risk_amount_inr"], 5000)
        self.assertEqual(result["signal_summary"], scenario["signal_summary"])

    def test_missing_required_field_raises_value_error(self) -> None:
        """Scenario missing required fields must raise ValueError naming the missing fields."""
        scenario = _make_valid_scenario()
        del scenario["root_cause"]
        del scenario["is_fraud_flagged"]

        with self.assertRaises(ValueError) as ctx:
            detect(scenario)

        error_message = str(ctx.exception)
        self.assertIn("is_fraud_flagged", error_message)
        self.assertIn("root_cause", error_message)


if __name__ == "__main__":
    unittest.main()
