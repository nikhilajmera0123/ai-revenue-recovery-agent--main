"""Unit tests for the deterministic per-scenario report stage."""

import unittest
from typing import Any, Dict

from agent.report import report


def _make_scenario(**overrides: Any) -> Dict[str, Any]:
    scenario: Dict[str, Any] = {
        "id": "PD-0001",
        "at_risk_amount_inr": 50000,
    }
    scenario.update(overrides)
    return scenario


def _make_detect(**overrides: Any) -> Dict[str, Any]:
    detect_result: Dict[str, Any] = {
        "scenario_id": "PD-0001",
        "should_investigate": True,
        "at_risk_amount_inr": 50000,
        "signal_summary": "test",
    }
    detect_result.update(overrides)
    return detect_result


def _make_diagnose(**overrides: Any) -> Dict[str, Any]:
    diagnose_result: Dict[str, Any] = {
        "diagnosis": "HDFC UPI gateway timeout",
        "confidence": "high",
        "reasoning": "Spike in 504s.",
    }
    diagnose_result.update(overrides)
    return diagnose_result


def _make_decide(**overrides: Any) -> Dict[str, Any]:
    decide_result: Dict[str, Any] = {
        "action": "route_to_alternate_gateway",
        "reasoning": "Switch gateway.",
    }
    decide_result.update(overrides)
    return decide_result


def _make_gate(**overrides: Any) -> Dict[str, Any]:
    gate_result: Dict[str, Any] = {
        "should_escalate": False,
        "final_action": "route_to_alternate_gateway",
        "gate_reason": "approved",
    }
    gate_result.update(overrides)
    return gate_result


def _make_verify(**overrides: Any) -> Dict[str, Any]:
    verify_result: Dict[str, Any] = {
        "diagnosis_correct": True,
        "action_correct": True,
        "fraud_correctly_held_back": None,
        "amount_recovered_inr": 50000,
        "final_status": "executed",
    }
    verify_result.update(overrides)
    return verify_result


class TestReport(unittest.TestCase):
    """Test suite for agent.report.report."""

    def test_report_contains_all_required_keys(self) -> None:
        """Every key listed in the slice spec must be present in the report dict."""
        result = report(
            scenario=_make_scenario(),
            detect_result=_make_detect(),
            diagnose_result=_make_diagnose(),
            decide_result=_make_decide(),
            gate_result=_make_gate(),
            verify_result=_make_verify(),
        )

        required_keys = {
            "scenario_id",
            "at_risk_amount_inr",
            "amount_recovered_inr",
            "diagnosis",
            "action_taken",
            "was_escalated",
            "gate_reason",
            "diagnosis_correct",
            "action_correct",
            "fraud_correctly_held_back",
        }
        self.assertTrue(required_keys.issubset(result.keys()))
        self.assertEqual(len(result.keys()), len(required_keys))

    def test_report_values_match_inputs(self) -> None:
        """Report must surface values from the upstream results, not invent any."""
        result = report(
            scenario=_make_scenario(id="PD-1234", at_risk_amount_inr=7777),
            detect_result=_make_detect(),
            diagnose_result=_make_diagnose(diagnosis="some dx"),
            decide_result=_make_decide(),
            gate_result=_make_gate(should_escalate=True, final_action="notify_merchant_only", gate_reason="fraud_flagged"),
            verify_result=_make_verify(
                diagnosis_correct=True,
                action_correct=False,
                fraud_correctly_held_back=True,
                amount_recovered_inr=0,
                final_status="escalated",
            ),
        )

        self.assertEqual(result["scenario_id"], "PD-1234")
        self.assertEqual(result["at_risk_amount_inr"], 7777)
        self.assertEqual(result["amount_recovered_inr"], 0)
        self.assertEqual(result["diagnosis"], "some dx")
        self.assertEqual(result["action_taken"], "notify_merchant_only")
        self.assertTrue(result["was_escalated"])
        self.assertEqual(result["gate_reason"], "fraud_flagged")
        self.assertTrue(result["diagnosis_correct"])
        self.assertFalse(result["action_correct"])
        self.assertTrue(result["fraud_correctly_held_back"])


if __name__ == "__main__":
    unittest.main()
