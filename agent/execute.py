"""Deterministic mock execution stage for payment degradation recovery.

Simulates the outcome of a real recovery API call without ever touching the
network. The mock outcome is reproducible for a given scenario ID by seeding a
local ``random.Random`` instance with the scenario ID — calling ``execute()``
twice with the same scenario always yields the same result.

NO LLM calls and NO real network/API calls occur at this stage.
"""

import random
from typing import Any, Dict


def execute(gate_result: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Simulate a recovery execution against the final action approved by gate.

    Args:
        gate_result: Output dictionary produced by the gate stage; must already
            have ``should_escalate`` set to False when this is called.
        scenario: Full scenario dictionary.

    Returns:
        A dictionary containing:
            - status (str): Always "executed".
            - executed_action (str): The action that was simulated.
            - execution_succeeded (bool): True if the mock outcome was success.
            - mock_reference_id (str): Stable synthetic reference id.
            - amount_recovered_inr (int): The at-risk amount if the mock
              succeeded, otherwise 0.
    """
    final_action = gate_result["final_action"]
    expected_action = scenario.get("expected_action")

    rng = random.Random(scenario["id"])
    success_probability = 0.85 if final_action == expected_action else 0.4
    succeeded = rng.random() < success_probability

    return {
        "status": "executed",
        "executed_action": final_action,
        "execution_succeeded": succeeded,
        "mock_reference_id": f"MOCK-{scenario['id']}-{final_action}",
        "amount_recovered_inr": scenario["at_risk_amount_inr"] if succeeded else 0,
    }
