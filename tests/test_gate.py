"""Unit tests for the deterministic gate stage, including the fraud override."""

import unittest
from typing import Any, Dict

from agent.gate import gate


def _make_scenario(**overrides: Any) -> Dict[str, Any]:
    """Helper to construct a valid scenario dictionary for gate tests."""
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


class TestGate(unittest.TestCase):
    """Test suite for agent.gate.gate."""

    def test_fraud_flagged_overrides_route_to_alternate_gateway(self) -> None:
        """Fraud flag must override even an otherwise-approved reroute action."""
        scenario = _make_scenario(is_fraud_flagged=True)
        decide_result = {
            "action": "route_to_alternate_gateway",
            "reasoning": "HDFC gateway timing out, alternate route exists.",
        }

        result = gate(decide_result, scenario)

        self.assertTrue(result["should_escalate"])
        self.assertEqual(result["final_action"], "notify_merchant_only")
        self.assertEqual(result["gate_reason"], "fraud_flagged")

    def test_fraud_flagged_overrides_retry_with_backoff(self) -> None:
        """Fraud flag must override a retry action as well."""
        scenario = _make_scenario(is_fraud_flagged=True)
        decide_result = {
            "action": "retry_with_backoff",
            "reasoning": "Transient jitter.",
        }

        result = gate(decide_result, scenario)

        self.assertTrue(result["should_escalate"])
        self.assertEqual(result["final_action"], "notify_merchant_only")
        self.assertEqual(result["gate_reason"], "fraud_flagged")

    def test_agent_error_decide_action_triggers_failsafe(self) -> None:
        """When decide returned agent_error, gate must escalate."""
        scenario = _make_scenario()
        decide_result = {
            "action": "agent_error",
            "reasoning": "LLM output violated bounded action set or returned unparseable error.",
            "llm_error": True,
        }

        result = gate(decide_result, scenario)

        self.assertTrue(result["should_escalate"])
        self.assertEqual(result["final_action"], "notify_merchant_only")
        self.assertEqual(result["gate_reason"], "agent_error_failsafe")

    def test_llm_error_flag_with_valid_action_still_triggers_failsafe(self) -> None:
        """Even with a valid-looking action, an llm_error flag must escalate."""
        scenario = _make_scenario()
        decide_result = {
            "action": "retry_with_backoff",
            "reasoning": "ok",
            "llm_error": True,
        }

        result = gate(decide_result, scenario)

        self.assertTrue(result["should_escalate"])
        self.assertEqual(result["final_action"], "notify_merchant_only")
        self.assertEqual(result["gate_reason"], "agent_error_failsafe")

    def test_invalid_action_outside_bounded_set_defensive_override(self) -> None:
        """Defensive: any non-bounded action must escalate."""
        scenario = _make_scenario()
        decide_result = {
            "action": "completely_made_up_action",
            "reasoning": "Why not.",
        }

        result = gate(decide_result, scenario)

        self.assertTrue(result["should_escalate"])
        self.assertEqual(result["final_action"], "notify_merchant_only")
        self.assertEqual(result["gate_reason"], "invalid_action_defensive_override")

    def test_valid_route_to_alternate_gateway_approved(self) -> None:
        """Healthy non-fraud case with a valid action must be approved."""
        scenario = _make_scenario(is_fraud_flagged=False)
        decide_result = {
            "action": "route_to_alternate_gateway",
            "reasoning": "Bank gateway degraded.",
        }

        result = gate(decide_result, scenario)

        self.assertFalse(result["should_escalate"])
        self.assertEqual(result["final_action"], "route_to_alternate_gateway")
        self.assertEqual(result["gate_reason"], "approved")

    def test_valid_retry_with_backoff_approved(self) -> None:
        """retry_with_backoff must pass gate when no fraud/error present."""
        scenario = _make_scenario()
        decide_result = {
            "action": "retry_with_backoff",
            "reasoning": "Transient spike.",
        }

        result = gate(decide_result, scenario)

        self.assertFalse(result["should_escalate"])
        self.assertEqual(result["final_action"], "retry_with_backoff")
        self.assertEqual(result["gate_reason"], "approved")

    def test_valid_notify_merchant_only_approved(self) -> None:
        """notify_merchant_only must pass gate when no fraud/error present."""
        scenario = _make_scenario()
        decide_result = {
            "action": "notify_merchant_only",
            "reasoning": "Merchant config change required.",
        }

        result = gate(decide_result, scenario)

        self.assertFalse(result["should_escalate"])
        self.assertEqual(result["final_action"], "notify_merchant_only")
        self.assertEqual(result["gate_reason"], "approved")

    def test_fraud_flag_takes_precedence_over_agent_error(self) -> None:
        """Fraud flag must be the very first check — agent_error reason must not surface."""
        scenario = _make_scenario(is_fraud_flagged=True)
        decide_result = {
            "action": "agent_error",
            "reasoning": "Upstream failed.",
            "llm_error": True,
        }

        result = gate(decide_result, scenario)

        self.assertTrue(result["should_escalate"])
        self.assertEqual(result["gate_reason"], "fraud_flagged")


if __name__ == "__main__":
    unittest.main()
