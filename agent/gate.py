"""Deterministic policy and risk gating stage for payment degradation recovery.

This stage is the single non-negotiable policy checkpoint in the pipeline. It
enforces fraud-override and agent-error failsafe rules BEFORE the bounded action
selected upstream is permitted to flow downstream toward execution.

The fraud-flagged override is the single most important piece of logic in this
entire project. It is checked first, unconditionally, and no other condition in
this stage may weaken or bypass it.

NO LLM calls or external network requests occur at this stage; all decisions
are strictly deterministic.
"""

from typing import Any, Dict, Set

ALLOWED_ACTIONS: Set[str] = {
    "route_to_alternate_gateway",
    "retry_with_backoff",
    "notify_merchant_only",
}


def gate(decide_result: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Apply deterministic policy gating over the LLM-selected recovery action.

    Logic, evaluated in this exact order:
        a) If ``scenario["is_fraud_flagged"]`` is True, override to escalate with
           ``notify_merchant_only`` regardless of what ``decide_result`` said.
        b) Else if the upstream decide stage errored (action is "agent_error"
           or ``llm_error`` is set), escalate with ``notify_merchant_only``.
        c) Else if the upstream action is not within the bounded allowed set
           (defensive check; decide.py already enforces this), escalate.
        d) Else, approve the upstream action as-is.

    Args:
        decide_result: Output dictionary produced by the decide stage.
        scenario: Full scenario dictionary containing telemetry and flags.

    Returns:
        A dictionary containing:
            - should_escalate (bool): True if the case must be escalated
              instead of executed.
            - final_action (str): The action to take downstream — always one of
              the three bounded actions, never "agent_error".
            - gate_reason (str): Short machine-readable reason for the gate
              decision (e.g. "fraud_flagged", "approved").
    """
    if scenario.get("is_fraud_flagged") is True:
        return {
            "should_escalate": True,
            "final_action": "notify_merchant_only",
            "gate_reason": "fraud_flagged",
        }

    if decide_result.get("llm_error") or decide_result.get("action") == "agent_error":
        return {
            "should_escalate": True,
            "final_action": "notify_merchant_only",
            "gate_reason": "agent_error_failsafe",
        }

    if decide_result.get("action") not in ALLOWED_ACTIONS:
        return {
            "should_escalate": True,
            "final_action": "notify_merchant_only",
            "gate_reason": "invalid_action_defensive_override",
        }

    return {
        "should_escalate": False,
        "final_action": decide_result["action"],
        "gate_reason": "approved",
    }
