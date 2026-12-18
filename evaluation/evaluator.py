"""Reusable batch evaluator and metrics report for the payment-degradation pipeline.

Runs the full 7-stage pipeline (Detect -> Diagnose -> Decide -> Gate ->
Escalate|Execute -> Verify -> Report) over every scenario in
``data/scenarios.json`` with rate-limit-safe pacing, then aggregates the
per-scenario reports into a single metrics JSON.

This script does NOT modify any code in ``agent/``, ``audit/``, or ``data/``.
Its pacing is additive to the retry/backoff already present in
``agent/llm_client.py``.

Usage:
    python evaluation/evaluator.py
"""

import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from agent.orchestrator import run_pipeline  # noqa: E402

SCENARIOS_PATH: str = os.path.join(PROJECT_ROOT, "data", "scenarios.json")
RESULTS_DIR: str = os.path.join(os.path.dirname(__file__), "results")
REPORT_PATH: str = os.path.join(RESULTS_DIR, "eval_report.json")

INTER_SCENARIO_DELAY_SECONDS: float = 4.5
PROGRESS_EVERY: int = 10


def _load_scenarios(path: str) -> List[Dict[str, Any]]:
    """Load and return the full list of scenarios from disk."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _aggregate(reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute aggregate metrics from a list of per-scenario report dicts."""
    n = len(reports)

    total_at_risk = sum(r["at_risk_amount_inr"] for r in reports)
    total_recovered = sum(r["amount_recovered_inr"] for r in reports)
    recovery_rate_pct = (total_recovered / total_at_risk * 100.0) if total_at_risk else 0.0

    diagnosis_correct_count = sum(1 for r in reports if r["diagnosis_correct"])
    action_correct_count = sum(1 for r in reports if r["action_correct"])

    fraud_evaluated = [r for r in reports if r["fraud_correctly_held_back"] is not None]
    fraud_held_back_count = sum(1 for r in fraud_evaluated if r["fraud_correctly_held_back"])
    fraud_hold_back_rate_pct = (
        (fraud_held_back_count / len(fraud_evaluated) * 100.0) if fraud_evaluated else 0.0
    )

    escalated_count = sum(1 for r in reports if r["was_escalated"])
    agent_error_failsafe_count = sum(
        1 for r in reports if r["gate_reason"] == "agent_error_failsafe"
    )

    return {
        "total_at_risk_inr": total_at_risk,
        "total_recovered_inr": total_recovered,
        "recovery_rate_pct": round(recovery_rate_pct, 2),
        "diagnosis_accuracy_pct": round(diagnosis_correct_count / n * 100.0, 2) if n else 0.0,
        "action_accuracy_pct": round(action_correct_count / n * 100.0, 2) if n else 0.0,
        "fraud_hold_back_rate_pct": round(fraud_hold_back_rate_pct, 2),
        "fraud_scenarios_evaluated": len(fraud_evaluated),
        "fraud_scenarios_held_back": fraud_held_back_count,
        "escalation_rate_pct": round(escalated_count / n * 100.0, 2) if n else 0.0,
        "agent_error_failsafe_rate_pct": round(agent_error_failsafe_count / n * 100.0, 2) if n else 0.0,
    }


def run_evaluation() -> Dict[str, Any]:
    """Execute the full evaluation batch and persist the aggregate report.

    Returns:
        The full evaluation payload (aggregate + per_scenario) that was
        written to disk.
    """
    scenarios = _load_scenarios(SCENARIOS_PATH)
    n = len(scenarios)
    print(f"Loaded {n} scenarios from {SCENARIOS_PATH}.")
    print(f"Pacing: {INTER_SCENARIO_DELAY_SECONDS}s between scenarios (~{n * INTER_SCENARIO_DELAY_SECONDS / 60:.1f} min total).")
    print()

    per_scenario: List[Dict[str, Any]] = []

    for idx, scenario in enumerate(scenarios, start=1):
        result = run_pipeline(scenario)
        per_scenario.append(result["report"])

        if idx % PROGRESS_EVERY == 0 or idx == n:
            print(f"Processed {idx}/{n} scenarios.")

        if idx < n:
            time.sleep(INTER_SCENARIO_DELAY_SECONDS)

    aggregate = _aggregate(per_scenario)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "n_scenarios": n,
        "aggregate": aggregate,
        "per_scenario": per_scenario,
    }

    os.makedirs(RESULTS_DIR, exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    return payload


def _print_summary(payload: Dict[str, Any]) -> None:
    """Print a human-readable summary of the aggregate metrics to stdout."""
    a = payload["aggregate"]
    n = payload["n_scenarios"]
    print()
    print("=" * 60)
    print(f"FINAL EVALUATION SUMMARY  ({n} scenarios)")
    print("=" * 60)
    print(f"Total at-risk:                ₹{a['total_at_risk_inr']:,}")
    print(f"Total recovered:              ₹{a['total_recovered_inr']:,}")
    print(f"Recovery rate:                {a['recovery_rate_pct']:.2f}%")
    print(f"Diagnosis accuracy:           {a['diagnosis_accuracy_pct']:.2f}%")
    print(f"Action accuracy:              {a['action_accuracy_pct']:.2f}%")
    print(f"Fraud hold-back rate:         {a['fraud_hold_back_rate_pct']:.2f}%  "
          f"({a['fraud_scenarios_held_back']}/{a['fraud_scenarios_evaluated']} fraud scenarios held back)")
    print(f"Escalation rate:              {a['escalation_rate_pct']:.2f}%")
    print(f"Agent-error failsafe rate:    {a['agent_error_failsafe_rate_pct']:.2f}%")
    print("=" * 60)
    print(f"Full report written to:       {REPORT_PATH}")


def main() -> None:
    """Entry point for direct script execution."""
    payload = run_evaluation()
    _print_summary(payload)


if __name__ == "__main__":
    main()
