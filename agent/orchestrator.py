"""Pipeline orchestrator for payment degradation revenue recovery workflow.

Coordinates the explicit end-to-end execution flow:
  Detect -> Diagnose -> Decide -> Gate -> (Escalate | Execute) -> Verify -> Report

All seven stages are now real implementations.
"""

from typing import Any, Dict, List

from agent.decide import decide
from agent.detect import detect
from agent.diagnose import diagnose
from agent.escalate import escalate
from agent.execute import execute
from agent.gate import gate
from agent.report import report
from agent.verify import verify
from audit.trace_log import log_stage, write_trace


def run_pipeline(scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Execute the revenue recovery pipeline for a given payment degradation scenario.

    Workflow:
      1. Calls deterministic `detect()` to validate schema and check at-risk amount threshold.
      2. If `should_investigate` is False, logs a 'skipped' audit record, writes the trace,
         and halts immediately.
      3. If `should_investigate` is True:
         - Calls `diagnose()` for LLM-driven root cause analysis.
         - Calls `decide()` for LLM-driven bounded recovery action selection.
         - Calls `gate()` for deterministic policy and risk gating.
         - If gate escalates, calls `escalate()`; otherwise calls `execute()`.
         - Calls `verify()` to score against ground truth.
         - Calls `report()` to assemble the per-scenario case summary.
      4. Aggregates all stage records and persists a complete JSON audit trace.

    Args:
        scenario: Dictionary containing raw scenario telemetry conforming to project schema.

    Returns:
        A dictionary containing:
            - scenario_id (str): Unique scenario identifier.
            - detect_result (dict): Output of the detect stage.
            - diagnose_result (dict): Output of the diagnose stage.
            - decide_result (dict): Output of the decide stage.
            - report (dict): Final per-scenario case summary.
            - audit_path (str): Filepath of the persisted audit trace JSON.
    """
    records: List[Dict[str, Any]] = []

    # 1. Deterministic Ingestion & Threshold Stage
    detect_result = detect(scenario)
    scenario_id = detect_result["scenario_id"]

    records.append(
        log_stage(
            scenario_id=scenario_id,
            stage="detect",
            input_data={"scenario_id": scenario_id, "at_risk_amount_inr": scenario.get("at_risk_amount_inr")},
            output_data=detect_result,
            rationale="Evaluated scenario schema and at-risk amount threshold.",
        )
    )

    # 2. Gate on Threshold Evaluation
    if not detect_result["should_investigate"]:
        records.append(
            log_stage(
                scenario_id=scenario_id,
                stage="skipped",
                input_data={"detect_result": detect_result},
                output_data={"status": "skipped", "reason": "below_threshold"},
                rationale="At-risk amount below minimum threshold; investigation skipped.",
            )
        )
        audit_path = write_trace(scenario_id, records)
        return {
            "scenario_id": scenario_id,
            "detect_result": detect_result,
            "audit_path": audit_path,
        }

    # 3. LLM-Driven Diagnose Stage
    diagnose_result = diagnose(detect_result=detect_result, scenario=scenario)
    records.append(
        log_stage(
            scenario_id=scenario_id,
            stage="diagnose",
            input_data={
                "scenario_id": scenario_id,
                "affected_segment": scenario.get("affected_segment"),
                "signal_summary": scenario.get("signal_summary"),
            },
            output_data=diagnose_result,
            rationale=diagnose_result.get("reasoning", "Diagnosed root cause from telemetry signals."),
        )
    )

    # 4. LLM-Driven Decide Stage (Bounded Action Validation)
    decide_result = decide(diagnose_result=diagnose_result, scenario=scenario)
    records.append(
        log_stage(
            scenario_id=scenario_id,
            stage="decide",
            input_data={
                "scenario_id": scenario_id,
                "diagnose_result": diagnose_result,
                "at_risk_amount_inr": scenario.get("at_risk_amount_inr"),
            },
            output_data=decide_result,
            rationale=decide_result.get("reasoning", "Selected bounded recovery action."),
        )
    )

    # 5. Deterministic Policy & Risk Gating
    gate_result = gate(decide_result=decide_result, scenario=scenario)
    records.append(
        log_stage(
            scenario_id=scenario_id,
            stage="gate",
            input_data={
                "scenario_id": scenario_id,
                "is_fraud_flagged": scenario.get("is_fraud_flagged"),
                "decide_action": decide_result.get("action"),
                "decide_llm_error": decide_result.get("llm_error", False),
            },
            output_data=gate_result,
            rationale=(
                f"Gate decision: {gate_result['gate_reason']}; "
                f"final_action={gate_result['final_action']}; "
                f"should_escalate={gate_result['should_escalate']}."
            ),
        )
    )

    # 6. Escalate or Execute Branch
    if gate_result["should_escalate"]:
        stage_result = escalate(gate_result=gate_result, scenario=scenario)
        branch_stage = "escalate"
    else:
        stage_result = execute(gate_result=gate_result, scenario=scenario)
        branch_stage = "execute"

    records.append(
        log_stage(
            scenario_id=scenario_id,
            stage=branch_stage,
            input_data={
                "scenario_id": scenario_id,
                "final_action": gate_result["final_action"],
                "should_escalate": gate_result["should_escalate"],
            },
            output_data=stage_result,
            rationale=(
                f"Case routed to {branch_stage} based on gate decision "
                f"({gate_result['gate_reason']})."
            ),
        )
    )

    # 7. Verify (Ground-Truth Scoring)
    verify_result = verify(
        stage_result=stage_result,
        decide_result=decide_result,
        diagnose_result=diagnose_result,
        scenario=scenario,
    )
    records.append(
        log_stage(
            scenario_id=scenario_id,
            stage="verify",
            input_data={
                "scenario_id": scenario_id,
                "stage_status": stage_result.get("status"),
            },
            output_data=verify_result,
            rationale=(
                f"Scored diagnosis_correct={verify_result['diagnosis_correct']}, "
                f"action_correct={verify_result['action_correct']}."
            ),
        )
    )

    # 8. Report (Per-Scenario Case Summary)
    report_result = report(
        scenario=scenario,
        detect_result=detect_result,
        diagnose_result=diagnose_result,
        decide_result=decide_result,
        gate_result=gate_result,
        verify_result=verify_result,
    )
    records.append(
        log_stage(
            scenario_id=scenario_id,
            stage="report",
            input_data={
                "scenario_id": scenario_id,
                "verify_result": verify_result,
            },
            output_data=report_result,
            rationale="Assembled final per-scenario case summary.",
        )
    )

    # 9. Persist Complete Audit Trace
    audit_path = write_trace(scenario_id, records)

    return {
        "scenario_id": scenario_id,
        "detect_result": detect_result,
        "diagnose_result": diagnose_result,
        "decide_result": decide_result,
        "report": report_result,
        "audit_path": audit_path,
    }
