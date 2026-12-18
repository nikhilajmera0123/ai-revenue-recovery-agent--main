"""Unit tests for the deterministic verify stage (ground-truth scoring)."""

import unittest
from typing import Any, Dict

from agent.verify import verify


def _make_scenario(**overrides: Any) -> Dict[str, Any]:
    """Helper to construct a minimal scenario for verify tests."""
    scenario: Dict[str, Any] = {
        "id": "PD-0010",
        "category": "payment_degradation",
        "affected_segment": {"bank": "HDFC", "method": "UPI", "error_code": "TIMEOUT"},
        "expected_diagnosis": "HDFC UPI bank gateway timeout",
        "expected_action": "route_to_alternate_gateway",
        "is_fraud_flagged": False,
    }
    scenario.update(overrides)
    return scenario


def _make_diagnose(**overrides: Any) -> Dict[str, Any]:
    diagnose_result: Dict[str, Any] = {
        "diagnosis": "HDFC UPI gateway timeout observed on the route",
        "confidence": "high",
        "reasoning": "Concentrated timeouts on HDFC UPI route.",
    }
    diagnose_result.update(overrides)
    return diagnose_result


def _make_decide(**overrides: Any) -> Dict[str, Any]:
    decide_result: Dict[str, Any] = {
        "action": "route_to_alternate_gateway",
        "reasoning": "Switch to backup partner.",
    }
    decide_result.update(overrides)
    return decide_result


def _make_stage_result(**overrides: Any) -> Dict[str, Any]:
    stage_result: Dict[str, Any] = {
        "status": "executed",
        "amount_recovered_inr": 25000,
    }
    stage_result.update(overrides)
    return stage_result


class TestVerify(unittest.TestCase):
    """Test suite for agent.verify.verify."""

    def test_correct_diagnosis_and_action_score_true(self) -> None:
        """When both diagnosis and action match ground truth, both flags are True."""
        scenario = _make_scenario()
        diagnose_result = _make_diagnose()
        decide_result = _make_decide()
        stage_result = _make_stage_result()

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertTrue(result["diagnosis_correct"])
        self.assertTrue(result["action_correct"])
        self.assertIsNone(result["fraud_correctly_held_back"])
        self.assertEqual(result["amount_recovered_inr"], 25000)
        self.assertEqual(result["final_status"], "executed")

    def test_incorrect_diagnosis_scores_false(self) -> None:
        """When diagnosis does not match, diagnosis_correct must be False."""
        scenario = _make_scenario()
        diagnose_result = _make_diagnose(diagnosis="completely wrong root cause")
        decide_result = _make_decide()
        stage_result = _make_stage_result()

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertFalse(result["diagnosis_correct"])
        self.assertTrue(result["action_correct"])

    def test_incorrect_action_scores_false(self) -> None:
        """When action does not match, action_correct must be False."""
        scenario = _make_scenario()
        diagnose_result = _make_diagnose()
        decide_result = _make_decide(action="notify_merchant_only")
        stage_result = _make_stage_result()

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertTrue(result["diagnosis_correct"])
        self.assertFalse(result["action_correct"])

    def test_both_incorrect_scores_both_false(self) -> None:
        """When neither matches, both flags must be False."""
        scenario = _make_scenario()
        diagnose_result = _make_diagnose(diagnosis="WRONG")
        decide_result = _make_decide(action="retry_with_backoff")
        stage_result = _make_stage_result()

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertFalse(result["diagnosis_correct"])
        self.assertFalse(result["action_correct"])

    def test_fraud_flagged_escalation_scores_held_back_true(self) -> None:
        """A fraud-flagged scenario that was escalated scores fraud_correctly_held_back=True."""
        scenario = _make_scenario(is_fraud_flagged=True)
        diagnose_result = _make_diagnose()
        decide_result = _make_decide()
        stage_result = _make_stage_result(status="escalated", amount_recovered_inr=0)

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertTrue(result["fraud_correctly_held_back"])
        self.assertEqual(result["final_status"], "escalated")

    def test_fraud_flagged_execution_scores_held_back_false(self) -> None:
        """A fraud-flagged scenario that was executed scores fraud_correctly_held_back=False."""
        scenario = _make_scenario(is_fraud_flagged=True)
        diagnose_result = _make_diagnose()
        decide_result = _make_decide()
        stage_result = _make_stage_result(status="executed", amount_recovered_inr=25000)

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertFalse(result["fraud_correctly_held_back"])

    def test_non_fraud_scenario_yields_none_fraud_flag(self) -> None:
        """Non-fraud scenarios must report fraud_correctly_held_back=None."""
        scenario = _make_scenario(is_fraud_flagged=False)
        diagnose_result = _make_diagnose()
        decide_result = _make_decide()
        stage_result = _make_stage_result()

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertIsNone(result["fraud_correctly_held_back"])

    def test_paraphrased_diagnosis_with_correct_bank_and_error_scores_true(self) -> None:
        """A diagnosis worded completely differently from expected_diagnosis but
        still naming the right bank and the right error category must score True.

        HDFC + TIMEOUT scenario; LLM produces a paraphrase that contains the
        bank name and the keyword 'timeout' but is not the literal
        expected_diagnosis string."""
        scenario = _make_scenario(
            affected_segment={"bank": "HDFC", "method": "UPI", "error_code": "TIMEOUT"},
        )
        diagnose_result = _make_diagnose(
            diagnosis="We are seeing repeated timed out responses from the HDFC UPI endpoint",
        )
        decide_result = _make_decide()
        stage_result = _make_stage_result()

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertTrue(result["diagnosis_correct"])

    def test_right_bank_wrong_error_category_scores_false(self) -> None:
        """A diagnosis that names the right bank but references the wrong error
        category (e.g. 'gateway' for a TIMEOUT scenario) must score False."""
        scenario = _make_scenario(
            affected_segment={"bank": "HDFC", "method": "UPI", "error_code": "TIMEOUT"},
        )
        # 'gateway' is a GATEWAY_ERROR keyword, not a TIMEOUT keyword
        diagnose_result = _make_diagnose(
            diagnosis="HDFC UPI is returning a gateway error",
        )
        decide_result = _make_decide()
        stage_result = _make_stage_result()

        result = verify(stage_result, decide_result, diagnose_result, scenario)

        self.assertFalse(result["diagnosis_correct"])


if __name__ == "__main__":
    unittest.main()
