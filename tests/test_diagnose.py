"""Unit tests for the LLM-driven diagnose stage."""

import unittest
from unittest.mock import patch
from typing import Any, Dict

from agent.diagnose import diagnose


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


class TestDiagnose(unittest.TestCase):
    """Test suite for agent.diagnose.diagnose."""

    @patch("agent.diagnose.call_llm")
    def test_successful_diagnosis(self, mock_call_llm) -> None:
        """Valid LLM response should return structured diagnosis, confidence, and reasoning."""
        mock_call_llm.return_value = {
            "diagnosis": "IDFC First EMI gateway outage",
            "confidence": "high",
            "reasoning": "High concentration of 500 SERVER_ERROR responses on IDFC First EMI route.",
        }

        scenario = _make_test_scenario()
        detect_result = {
            "scenario_id": "PD-0012",
            "should_investigate": True,
            "at_risk_amount_inr": 42000,
            "signal_summary": scenario["signal_summary"],
        }

        result = diagnose(detect_result, scenario)

        self.assertEqual(result["diagnosis"], "IDFC First EMI gateway outage")
        self.assertEqual(result["confidence"], "high")
        self.assertEqual(
            result["reasoning"],
            "High concentration of 500 SERVER_ERROR responses on IDFC First EMI route.",
        )
        self.assertNotIn("llm_error", result)

    @patch("agent.diagnose.call_llm")
    def test_llm_error_passthrough(self, mock_call_llm) -> None:
        """When call_llm returns an llm_error, diagnose should return structured agent_error."""
        mock_call_llm.return_value = {
            "llm_error": True,
            "raw_response": "Malformed non-JSON output",
        }

        scenario = _make_test_scenario()
        detect_result = {
            "scenario_id": "PD-0012",
            "should_investigate": True,
            "at_risk_amount_inr": 42000,
            "signal_summary": scenario["signal_summary"],
        }

        result = diagnose(detect_result, scenario)

        self.assertEqual(result["diagnosis"], "agent_error")
        self.assertEqual(result["confidence"], "low")
        self.assertTrue(result.get("llm_error"))
        self.assertIn("unparseable", result["reasoning"])

    @patch("agent.diagnose.call_llm")
    def test_ground_truth_not_leaked_in_prompt(self, mock_call_llm) -> None:
        """Verify that expected_diagnosis, expected_action, and should_agent_act are never sent to LLM."""
        mock_call_llm.return_value = {
            "diagnosis": "Some diagnosis",
            "confidence": "medium",
            "reasoning": "Some reasoning",
        }

        scenario = _make_test_scenario(
            expected_diagnosis="SECRET_EXPECTED_DIAGNOSIS_XYZ",
            expected_action="SECRET_EXPECTED_ACTION_ABC",
        )
        detect_result = {
            "scenario_id": "PD-0012",
            "should_investigate": True,
            "at_risk_amount_inr": 42000,
            "signal_summary": scenario["signal_summary"],
        }

        diagnose(detect_result, scenario)

        # Inspect prompt passed into call_llm
        call_kwargs = mock_call_llm.call_args[1]
        user_prompt = call_kwargs.get("user_prompt", "")
        system_prompt = call_kwargs.get("system_prompt", "")

        self.assertNotIn("SECRET_EXPECTED_DIAGNOSIS_XYZ", user_prompt)
        self.assertNotIn("SECRET_EXPECTED_ACTION_ABC", user_prompt)
        self.assertNotIn("SECRET_EXPECTED_DIAGNOSIS_XYZ", system_prompt)
        self.assertNotIn("SECRET_EXPECTED_ACTION_ABC", system_prompt)


if __name__ == "__main__":
    unittest.main()
