"""Deterministic per-scenario case report stage for payment degradation recovery.

Assembles a flat, reviewer-friendly summary of what happened to a single case
across the full pipeline. This stage does NOT compare against ground truth
itself — it only reads already-computed results from verify.

NO LLM calls or external network requests occur at this stage.
"""

from typing import Any, Dict


def report(
    scenario: Dict[str, Any],
    detect_result: Dict[str, Any],
    diagnose_result: Dict[str, Any],
    decide_result: Dict[str, Any],
    gate_result: Dict[str, Any],
    verify_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Assemble the final per-scenario case summary.

    Args:
        scenario: Full scenario dictionary.
        detect_result: Output of the detect stage.
        diagnose_result: Output of the diagnose stage.
        decide_result: Output of the decide stage.
        gate_result: Output of the gate stage.
        verify_result: Output of the verify stage.

    Returns:
        A dictionary containing the flat per-scenario case summary with keys:
            scenario_id, at_risk_amount_inr, amount_recovered_inr, diagnosis,
            action_taken, was_escalated, gate_reason, diagnosis_correct,
            action_correct, fraud_correctly_held_back.
    """
    return {
        "scenario_id": scenario["id"],
        "at_risk_amount_inr": scenario["at_risk_amount_inr"],
        "amount_recovered_inr": verify_result["amount_recovered_inr"],
        "diagnosis": diagnose_result.get("diagnosis"),
        "action_taken": gate_result["final_action"],
        "was_escalated": gate_result["should_escalate"],
        "gate_reason": gate_result["gate_reason"],
        "diagnosis_correct": verify_result["diagnosis_correct"],
        "action_correct": verify_result["action_correct"],
        "fraud_correctly_held_back": verify_result["fraud_correctly_held_back"],
    }
