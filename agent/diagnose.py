"""LLM-driven root cause diagnosis stage for payment degradation scenarios.

Analyzes payment degradation signals and affected segment data (bank, payment method, error code)
to determine the most probable underlying root cause and assign a confidence rating.

Ground-truth evaluation fields (`expected_diagnosis`, `expected_action`, `should_agent_act`)
are strictly isolated and NEVER exposed to the model.
"""

from typing import Any, Dict

from agent.llm_client import call_llm

DIAGNOSE_SYSTEM_PROMPT: str = """You are an expert Payment Reliability Engineering AI for Razorpay.
Your task is to analyze telemetry from a payment degradation incident and identify the most likely root cause.

Given the signal summary and affected segment details (such as bank, payment method, error code, device, or city), determine what failure or bottleneck is causing transaction failures.

You must respond ONLY with a valid JSON object matching this exact schema:
{
  "diagnosis": "<short concise root cause string>",
  "confidence": "<low|medium|high>",
  "reasoning": "<1-2 sentence technical explanation>"
}

Do not include markdown code block fences, explanations outside the JSON, or extra fields.
"""


def diagnose(detect_result: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Diagnose the root cause of an anomalous payment degradation scenario using LLM inference.

    Args:
        detect_result: Output dictionary produced by the detect stage.
        scenario: Full scenario dictionary containing telemetry and affected segment details.

    Returns:
        A dictionary containing:
            - diagnosis (str): Identified root cause description, or 'agent_error' upon failure.
            - confidence (str): 'low', 'medium', or 'high'.
            - reasoning (str): Concise 1-2 sentence explanation.
            - llm_error (bool, optional): Present and True if the LLM invocation or parsing failed.
    """
    affected_segment = scenario.get("affected_segment", {})
    signal_summary = scenario.get("signal_summary", "")
    context = scenario.get("context", {})

    user_prompt = (
        f"Incident Telemetry:\n"
        f"- Signal Summary: {signal_summary}\n"
        f"- Affected Segment: {affected_segment}\n"
        f"- Additional Context: {context}\n\n"
        f"Analyze the evidence and provide the root cause diagnosis."
    )

    llm_result = call_llm(
        system_prompt=DIAGNOSE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        expect_json=True,
    )

    if (
        llm_result.get("llm_error")
        or "diagnosis" not in llm_result
        or "confidence" not in llm_result
    ):
        return {
            "diagnosis": "agent_error",
            "confidence": "low",
            "reasoning": "LLM returned unparseable output after retry",
            "llm_error": True,
        }

    return {
        "diagnosis": str(llm_result["diagnosis"]),
        "confidence": str(llm_result["confidence"]).lower(),
        "reasoning": str(llm_result.get("reasoning", "")),
    }
