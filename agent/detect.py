"""Deterministic detection and ingestion threshold module for payment degradation scenarios.

This module serves as the initial, deterministic entry point into the revenue recovery pipeline.
It performs schema validation on incoming scenario data and evaluates whether the financial
exposure (at-risk amount) meets or exceeds the minimum threshold required for agent investigation.

NO LLM calls or external network requests occur at this stage; all decisions are strictly deterministic.
"""

from typing import Any, Dict, List, Set

REQUIRED_SCENARIO_FIELDS: Set[str] = {
    "id",
    "category",
    "generated_at",
    "signal_summary",
    "root_cause",
    "affected_segment",
    "at_risk_amount_inr",
    "is_fraud_flagged",
    "expected_diagnosis",
    "expected_action",
    "should_agent_act",
    "notes",
    "context",
}


def detect(scenario: Dict[str, Any], min_amount_threshold: int = 10000) -> Dict[str, Any]:
    """Validate scenario schema and evaluate financial threshold for investigation.

    This function represents the deterministic ingestion/threshold stage of the pipeline.
    It validates that the input scenario strictly conforms to the expected schema and
    determines if the financial exposure is significant enough to warrant agent investigation.
    No reasoning or generative LLM inferences occur at this stage.

    Args:
        scenario: Dictionary containing payment degradation scenario data.
        min_amount_threshold: Minimum at-risk amount in INR required to trigger investigation (default: 10,000).

    Returns:
        A dictionary containing:
            - scenario_id (str): Unique identifier of the scenario.
            - should_investigate (bool): True if at_risk_amount_inr >= min_amount_threshold, False otherwise.
            - at_risk_amount_inr (int): Total revenue amount at risk in INR.
            - signal_summary (str): Summary description of the degradation signal.

    Raises:
        ValueError: If any required scenario fields are missing from the input dictionary.
    """
    missing_fields: List[str] = [
        field for field in sorted(REQUIRED_SCENARIO_FIELDS) if field not in scenario
    ]
    if missing_fields:
        raise ValueError(
            f"Scenario schema validation failed. Missing required field(s): {', '.join(missing_fields)}"
        )

    at_risk_amount: int = scenario["at_risk_amount_inr"]
    should_investigate: bool = bool(at_risk_amount >= min_amount_threshold)

    return {
        "scenario_id": scenario["id"],
        "should_investigate": should_investigate,
        "at_risk_amount_inr": at_risk_amount,
        "signal_summary": scenario["signal_summary"],
    }
