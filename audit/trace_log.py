"""Audit trail logging and trace file writer module.

Provides structured auditing for every pipeline stage, recording scenario ID,
stage name, ISO timestamp, inputs, outputs, and operational rationales.
"""

from datetime import datetime, timezone
import json
import os
from typing import Any, Dict, List


def log_stage(
    scenario_id: str,
    stage: str,
    input_data: Dict[str, Any],
    output_data: Dict[str, Any],
    rationale: str = "",
) -> Dict[str, Any]:
    """Record an audit entry for a single pipeline stage execution.

    Args:
        scenario_id: Unique identifier for the scenario being processed.
        stage: Name of the current pipeline stage (e.g., 'detect', 'diagnose').
        input_data: Dictionary of input data received by this stage.
        output_data: Dictionary of output data produced by this stage.
        rationale: Human/AI explanation for decisions or actions taken in this stage.

    Returns:
        A dictionary containing the structured audit record.
    """
    return {
        "scenario_id": scenario_id,
        "stage": stage,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "input": input_data,
        "output": output_data,
        "rationale": rationale,
    }


def write_trace(
    scenario_id: str,
    records: List[Dict[str, Any]],
    out_dir: str = "audit/traces",
) -> str:
    """Write an ordered list of audit records to a JSON trace file.

    Args:
        scenario_id: Unique identifier for the scenario.
        records: List of structured audit record dictionaries to persist.
        out_dir: Directory path where the trace file should be stored.

    Returns:
        The relative file path of the written JSON trace file.
    """
    os.makedirs(out_dir, exist_ok=True)
    file_path = os.path.join(out_dir, f"{scenario_id}.json")

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)

    return file_path
