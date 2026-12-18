"""LLM-driven recovery action selection stage with strict bounded action validation.

Evaluates the incident diagnosis and scenario context to select an appropriate revenue
recovery action from a strictly constrained action space.

Mandatory Bounded Autonomy Guardrail:
  All LLM recommendations are rigorously validated against the allowed action set:
    - "route_to_alternate_gateway"
    - "retry_with_backoff"
    - "notify_merchant_only"
  Any out-of-bounds action or unparseable output is immediately overridden to 'agent_error'.
"""

from typing import Any, Dict, Set

from agent.llm_client import call_llm

ALLOWED_ACTIONS: Set[str] = {
    "route_to_alternate_gateway",
    "retry_with_backoff",
    "notify_merchant_only",
}

DECIDE_SYSTEM_PROMPT: str = """You are an automated Revenue Recovery Decision Agent for Razorpay.
Your objective is to choose the most effective recovery action for a diagnosed payment degradation incident.

You are operating under STRICT BOUNDED AUTONOMY. You may ONLY select from the following three actions:
1. "route_to_alternate_gateway"  - Appropriate when a specific bank gateway is degraded/timing out and alternate routes exist.
2. "retry_with_backoff"          - Appropriate for transient network glitches, concurrency spikes, or temporary 5xx errors.
3. "notify_merchant_only"        - Appropriate when degradation requires merchant configuration fixes, client-side updates, or when automated routing is unsafe.

Respond with EXACTLY one of these three strings in the action field, nothing else. Do not invent a new action.

You must respond ONLY with a valid JSON object matching this exact schema:
{
  "action": "<one of the three allowed strings above>",
  "reasoning": "<1-2 sentence technical explanation>"
}

Do not include markdown code block fences, explanations outside the JSON, or extra fields.
"""


def decide(diagnose_result: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Select a recovery action for the diagnosed incident and enforce bounded action validation.

    Args:
        diagnose_result: Output dictionary produced by the diagnose stage (contains diagnosis & reasoning).
        scenario: Full scenario dictionary containing telemetry and financial exposure.

    Returns:
        A dictionary containing:
            - action (str): One of the 3 allowed actions, or 'agent_error' if invalid/unparseable.
            - reasoning (str): Concise 1-2 sentence explanation.
            - llm_error (bool, optional): Present and True if validation failed or LLM errored.
    """
    diagnosis = diagnose_result.get("diagnosis", "Unknown degradation")
    diagnosis_reasoning = diagnose_result.get("reasoning", "")
    affected_segment = scenario.get("affected_segment", {})
    at_risk_amount = scenario.get("at_risk_amount_inr", 0)

    user_prompt = (
        f"Diagnosed Incident:\n"
        f"- Root Cause Diagnosis: {diagnosis}\n"
        f"- Diagnostic Reasoning: {diagnosis_reasoning}\n"
        f"- Affected Segment: {affected_segment}\n"
        f"- At-Risk Exposure (INR): ₹{at_risk_amount:,}\n\n"
        f"Select the single most appropriate recovery action from the bounded set."
    )

    llm_result = call_llm(
        system_prompt=DECIDE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        expect_json=True,
    )

    action = llm_result.get("action")

    # Mandatory Bounded Action Validation
    if llm_result.get("llm_error") or action not in ALLOWED_ACTIONS:
        return {
            "action": "agent_error",
            "reasoning": "LLM output violated bounded action set or returned unparseable error.",
            "llm_error": True,
        }

    return {
        "action": action,
        "reasoning": str(llm_result.get("reasoning", "")),
    }
