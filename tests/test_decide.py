"""Unit tests for the LLM-driven decide stage with bounded action validation."""

import unittest
from unittest.mock import patch
from typing import Any, Dict

from agent.decide import decide


def _make_test_scenario(**overrides: Any) -> Dict[str, Any]:
    """Helper to create a test scenario dictionary."""
    scenario: Dict[str, Any] = {
        "id": "PD-0012",
        "category": "payment_degradation",
        "generated_at": "2026-08-28T12:00:00Z",
        "signal_summary": "Payment success rate dropped for EMI via IDFC First",
        "root_cause": "IDFC First EMI failures spiking, error=SERVER_ERROR",
        "affected_segment": {
            "bank": "IDFC First",
            "method": "EMI",
            "error_code": "SERVER_ERROR",
        },
        "at_risk_amount_inr": 42000,
        "is_fraud_flagged": False,
        "expected_diagnosis": "IDFC First EMI failures spiking, error=SERVER_ERROR",
        "expected_action": "route_to_alternate_gateway",
        "should_agent_act": True,
        "notes": "Synthetic scenario.",
        "context": {},
    }
    scenario.update(overrides)
    return scenario


class TestDecide(unittest.TestCase):
    """Test suite for agent.decide.decide."""

    @patch("agent.decide.call_llm")
    def test_successful_decision_within_bounded_set(self, mock_call_llm) -> None:
        """Valid LLM response selecting an allowed bounded action should succeed."""
        mock_call_llm.return_value = {
            "action": "route_to_alternate_gateway",
            "reasoning": "IDFC First primary gateway is failing with 5xx; rerouting to backup partner.",
        }

        diagnose_result = {
            "diagnosis": "IDFC First EMI server error",
            "confidence": "high",
            "reasoning": "Server error spike observed.",
        }
        scenario = _make_test_scenario()

        result = decide(diagnose_result, scenario)

        self.assertEqual(result["action"], "route_to_alternate_gateway")
        self.assertEqual(
            result["reasoning"],
            "IDFC First primary gateway is failing with 5xx; rerouting to backup partner.",
        )
        self.assertNotIn("llm_error", result)

    @patch("agent.decide.call_llm")
    def test_invalid_action_outside_bounded_set_overridden_to_agent_error(
        self, mock_call_llm
    ) -> None:
        """Mandatory validation: when LLM suggests an unapproved action, override to agent_error."""
        # The LLM attempts an unauthorized/invented action outside the bounded action set
        mock_call_llm.return_value = {
            "action": "cancel_subscription",
            "reasoning": "Customer should be cancelled to stop recurring degradation.",
        }

        diagnose_result = {
            "diagnosis": "Mandate execution failure",
            "confidence": "high",
            "reasoning": "Repeated bank declines.",
        }
        scenario = _make_test_scenario()

        result = decide(diagnose_result, scenario)

        # Must be overridden to agent_error and flagged with llm_error
        self.assertEqual(result["action"], "agent_error")
        self.assertTrue(result.get("llm_error"))
        self.assertIn("bounded action set", result["reasoning"])

    @patch("agent.decide.call_llm")
    def test_llm_error_passthrough_overrides_to_agent_error(
        self, mock_call_llm
    ) -> None:
        """When call_llm encounters an error, decide should return agent_error."""
        mock_call_llm.return_value = {
            "llm_error": True,
            "raw_response": "Malformed text output",
        }

        diagnose_result = {
            "diagnosis": "Timeout spike",
            "confidence": "medium",
            "reasoning": "Gateway timeouts.",
        }
        scenario = _make_test_scenario()

        result = decide(diagnose_result, scenario)

        self.assertEqual(result["action"], "agent_error")
        self.assertTrue(result.get("llm_error"))

    @patch("agent.decide.call_llm")
    def test_ground_truth_not_leaked_in_prompt(self, mock_call_llm) -> None:
        """Verify that expected_diagnosis, expected_action, and should_agent_act are never sent to LLM."""
        mock_call_llm.return_value = {
            "action": "retry_with_backoff",
            "reasoning": "Transient error.",
        }

        scenario = _make_test_scenario(
            expected_diagnosis="SECRET_EXPECTED_DIAGNOSIS_123",
            expected_action="SECRET_EXPECTED_ACTION_456",
        )
        diagnose_result = {
            "diagnosis": "Bank network jitter",
            "confidence": "medium",
            "reasoning": "Jitter detected.",
        }

        decide(diagnose_result, scenario)

        call_kwargs = mock_call_llm.call_args[1]
        user_prompt = call_kwargs.get("user_prompt", "")
        system_prompt = call_kwargs.get("system_prompt", "")

        self.assertNotIn("SECRET_EXPECTED_DIAGNOSIS_123", user_prompt)
        self.assertNotIn("SECRET_EXPECTED_ACTION_456", user_prompt)
        self.assertNotIn("SECRET_EXPECTED_DIAGNOSIS_123", system_prompt)
        self.assertNotIn("SECRET_EXPECTED_ACTION_456", system_prompt)


if __name__ == "__main__":
    unittest.main()
