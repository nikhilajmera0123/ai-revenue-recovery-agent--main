"""Unit tests for the deterministic mock execute stage, including reproducibility."""

import unittest
from typing import Any, Dict

from agent.execute import execute


def _make_scenario(**overrides: Any) -> Dict[str, Any]:
    """Helper to construct a minimal scenario for execute tests."""
    scenario: Dict[str, Any] = {
        "id": "PD-0007",
        "category": "payment_degradation",
        "at_risk_amount_inr": 30000,
        "is_fraud_flagged": False,
        "expected_action": "route_to_alternate_gateway",
    }
    scenario.update(overrides)
    return scenario


def _make_gate_result(**overrides: Any) -> Dict[str, Any]:
    """Helper to construct a minimal gate result for execute tests."""
    gate_result: Dict[str, Any] = {
        "should_escalate": False,
        "final_action": "route_to_alternate_gateway",
        "gate_reason": "approved",
    }
    gate_result.update(overrides)
    return gate_result


class TestExecute(unittest.TestCase):
    """Test suite for agent.execute.execute."""

    def test_successful_execution_returns_full_recovery(self) -> None:
        """Across many distinct scenario ids, every success must return full at-risk amount."""
        gate_result = _make_gate_result(final_action="route_to_alternate_gateway")
        at_risk = 12345

        success_results = []
        for i in range(200):
            scenario = _make_scenario(id=f"PD-S-{i:04d}", at_risk_amount_inr=at_risk)
            r = execute(gate_result, scenario)
            if r["execution_succeeded"]:
                success_results.append(r)

        self.assertTrue(len(success_results) > 0, "Expected at least one success across 200 scenarios")
        for r in success_results:
            self.assertEqual(r["amount_recovered_inr"], at_risk)

    def test_failed_execution_returns_zero_recovery(self) -> None:
        """Across many distinct scenario ids, every failure must return 0 recovered."""
        gate_result = _make_gate_result(final_action="route_to_alternate_gateway")

        failure_results = []
        for i in range(200):
            scenario = _make_scenario(id=f"PD-F-{i:04d}", at_risk_amount_inr=12345)
            r = execute(gate_result, scenario)
            if not r["execution_succeeded"]:
                failure_results.append(r)

        self.assertTrue(len(failure_results) > 0, "Expected at least one failure across 200 scenarios")
        for r in failure_results:
            self.assertEqual(r["amount_recovered_inr"], 0)

    def test_execution_is_reproducible_for_same_scenario(self) -> None:
        """Calling execute twice with the same scenario must yield the same outcome."""
        scenario = _make_scenario(id="PD-0003", at_risk_amount_inr=20000)
        gate_result = _make_gate_result(final_action="route_to_alternate_gateway")

        r1 = execute(gate_result, scenario)
        r2 = execute(gate_result, scenario)

        self.assertEqual(r1["execution_succeeded"], r2["execution_succeeded"])
        self.assertEqual(r1["amount_recovered_inr"], r2["amount_recovered_inr"])
        self.assertEqual(r1["mock_reference_id"], r2["mock_reference_id"])

    def test_execution_different_scenarios_can_have_different_outcomes(self) -> None:
        """Different scenario ids should not be locked to the same outcome (sanity)."""
        outcomes = set()
        for i in range(20):
            scenario = _make_scenario(id=f"PD-{(i+1):04d}")
            gate_result = _make_gate_result(final_action="route_to_alternate_gateway")
            outcomes.add(execute(gate_result, scenario)["execution_succeeded"])

        self.assertGreater(
            len(outcomes), 1, "Expected at least some variation across distinct scenario ids"
        )

    def test_mock_reference_id_is_stable(self) -> None:
        """mock_reference_id must be deterministic and include scenario id + action."""
        scenario = _make_scenario(id="PD-7777")
        gate_result = _make_gate_result(final_action="retry_with_backoff")

        r1 = execute(gate_result, scenario)
        r2 = execute(gate_result, scenario)

        self.assertEqual(r1["mock_reference_id"], "MOCK-PD-7777-retry_with_backoff")
        self.assertEqual(r2["mock_reference_id"], "MOCK-PD-7777-retry_with_backoff")

    def test_status_and_executed_action_reflect_gate(self) -> None:
        """status must be 'executed' and executed_action must echo the gate's final_action."""
        scenario = _make_scenario(id="PD-5555")
        gate_result = _make_gate_result(final_action="notify_merchant_only")

        r = execute(gate_result, scenario)

        self.assertEqual(r["status"], "executed")
        self.assertEqual(r["executed_action"], "notify_merchant_only")


if __name__ == "__main__":
    unittest.main()
