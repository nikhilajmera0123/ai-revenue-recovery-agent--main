"""Deterministic human-in-the-loop escalation stage for payment degradation recovery.

When the gate stage determines a case must be escalated, this stage produces a
merchant notification stub (no real network calls) and marks the case as
escalated with zero recovered amount.

NO LLM calls or external network requests occur at this stage.
"""

from typing import Any, Dict


def escalate(gate_result: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Build a merchant notification stub and mark the case as escalated.

    Args:
        gate_result: Output dictionary produced by the gate stage.
        scenario: Full scenario dictionary.

    Returns:
        A dictionary containing:
            - status (str): Always "escalated".
            - notification_sent (bool): Always True (stubbed, not actually sent).
            - notification_stub (str): Human-readable notification line.
            - amount_recovered_inr (int): Always 0 for escalated cases.
    """
    return {
        "status": "escalated",
        "notification_sent": True,
        "notification_stub": (
            f"Merchant notified: manual review required for {scenario['id']} "
            f"(reason: {gate_result['gate_reason']})"
        ),
        "amount_recovered_inr": 0,
    }
