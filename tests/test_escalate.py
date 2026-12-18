"""Unit tests for the deterministic escalate stage."""

import unittest
from typing import Any, Dict

from agent.escalate import escalate


def _make_scenario(**overrides: Any) -> Dict[str, Any]:
    """Helper to construct a minimal scenario for escalate tests."""
    scenario: Dict[str, Any] = {
        "id": "PD-0042",
        "category": "payment_degradation",
        "at_risk_amount_inr": 50000,
        "is_fraud_flagged": True,
    }
    scenario.update(overrides)
    return scenario


class TestEscalate(unittest.TestCase):
    """Test suite for agent.escalate.escalate."""

    def test_escalation_returns_escalated_status(self) -> None:
        """Escalation must always report status='escalated'."""
        scenario = _make_scenario()
        gate_result = {
            "should_escalate": True,
            "final_action": "notify_merchant_only",
            "gate_reason": "fraud_flagged",
        }

        result = escalate(gate_result, scenario)

        self.assertEqual(result["status"], "escalated")
        self.assertTrue(result["notification_sent"])
        self.assertEqual(result["amount_recovered_inr"], 0)

    def test_notification_stub_contains_scenario_id_and_reason(self) -> None:
        """The notification stub must surface both the scenario id and the gate reason."""
        scenario = _make_scenario(id="PD-0099")
        gate_result = {
            "should_escalate": True,
            "final_action": "notify_merchant_only",
            "gate_reason": "agent_error_failsafe",
        }

        result = escalate(gate_result, scenario)

        self.assertIn("PD-0099", result["notification_stub"])
        self.assertIn("agent_error_failsafe", result["notification_stub"])

    def test_zero_recovery_for_escalated_cases(self) -> None:
        """An escalated case must never report any recovered amount."""
        scenario = _make_scenario(at_risk_amount_inr=999999)
        gate_result = {
            "should_escalate": True,
            "final_action": "notify_merchant_only",
            "gate_reason": "fraud_flagged",
        }

        result = escalate(gate_result, scenario)

        self.assertEqual(result["amount_recovered_inr"], 0)


if __name__ == "__main__":
    unittest.main()
