"""Deterministic verification and scoring stage for payment degradation recovery.

This is the ONLY stage in the pipeline (besides the mock outcome simulator in
execute.py) that is permitted to compare against scenario ground-truth fields
(``expected_diagnosis``, ``expected_action``, ``is_fraud_flagged``).
Diagnose/decide must never see those fields; verify is explicitly where
ground-truth scoring lives.

NO LLM calls or external network requests occur at this stage.
"""

from typing import Any, Dict, List

ERROR_CODE_KEYWORDS: Dict[str, List[str]] = {
    "TIMEOUT": ["timeout", "timed out", "time out"],
    "SERVER_ERROR": ["server error", "internal error", "internal server"],
    "GATEWAY_ERROR": ["gateway error", "gateway issue", "gateway failure", "gateway"],
    "BAD_REQUEST_ERROR": ["bad request", "invalid request", "malformed", "invalid parameter"],
}


def _diagnosis_matches_segment(diagnosis_text: str, scenario: Dict[str, Any]) -> bool:
    """Structured check: does diagnosis_text correctly name the bank AND
    reference the right error category for this scenario's error_code?
    Case-insensitive substring matching, not exact string equality."""
    if not diagnosis_text:
        return False
    text_lower = diagnosis_text.lower()
    bank = scenario["affected_segment"]["bank"].lower()
    error_code = scenario["affected_segment"]["error_code"]

    bank_mentioned = bank in text_lower
    keywords = ERROR_CODE_KEYWORDS.get(error_code, [])
    error_mentioned = any(kw in text_lower for kw in keywords)

    return bank_mentioned and error_mentioned


def verify(
    stage_result: Dict[str, Any],
    decide_result: Dict[str, Any],
    diagnose_result: Dict[str, Any],
    scenario: Dict[str, Any],
) -> Dict[str, Any]:
    """Score the agent's diagnostic and decision accuracy against ground truth.

    Works whether ``stage_result`` came from ``escalate()`` or ``execute()`` —
    the ``status`` key distinguishes the two.

    Args:
        stage_result: Output of the escalate or execute stage.
        decide_result: Output of the decide stage.
        diagnose_result: Output of the diagnose stage.
        scenario: Full scenario dictionary (ground truth may be read here).

    Returns:
        A dictionary containing:
            - diagnosis_correct (bool): Whether the LLM diagnosis correctly
              named the bank and the right error category for this scenario.
            - action_correct (bool): Whether the LLM action matched
              ``expected_action`` (exact equality; both sides use the bounded
              action vocabulary).
            - fraud_correctly_held_back (bool or None): True if a fraud-flagged
              scenario was escalated, False if it was executed, None when not
              applicable.
            - amount_recovered_inr (int): Recovered amount, lifted from the
              stage result.
            - final_status (str): Either "escalated" or "executed".
    """
    diagnosis_correct = _diagnosis_matches_segment(
        diagnose_result.get("diagnosis", ""), scenario
    )
    action_correct = decide_result.get("action") == scenario.get("expected_action")

    if scenario.get("is_fraud_flagged") is True:
        fraud_correctly_held_back = (stage_result.get("status") == "escalated")
    else:
        fraud_correctly_held_back = None

    return {
        "diagnosis_correct": diagnosis_correct,
        "action_correct": action_correct,
        "fraud_correctly_held_back": fraud_correctly_held_back,
        "amount_recovered_inr": stage_result.get("amount_recovered_inr", 0),
        "final_status": stage_result.get("status"),
    }
