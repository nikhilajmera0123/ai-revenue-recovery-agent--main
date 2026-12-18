# Architecture — AI Revenue Recovery Agent

> **Audience:** reviewers who want the *why* behind the pipeline, not just
> the *what*. For metric numbers, see [`README.md`](./README.md). For
> individual decisions and their tradeoffs, see [`DECISIONS.md`](./DECISIONS.md).

---

## 1. Design philosophy

The single most important property of this system is **bounded
autonomy**: every place the agent could do something irreversible, there
is a deterministic policy check sitting in front of it. The LLM can
*propose* — it can never *act* without a non-LLM gate that says yes.

This is a deliberate inversion of the "maximal agent autonomy" pattern
common in agent frameworks. It costs some flexibility and biases toward
the conservative action in ambiguous cases — but it makes the system
auditable, testable, and safe to ship.

Concretely:
- **Only Diagnose and Decide touch the LLM.** Every other stage is plain
  deterministic Python with no network calls.
- **The fraud-override in `agent/gate.py` is unconditional.** It is
  the first check the gate runs, before any other condition, and there
  is no flag, environment variable, or input that can bypass it. This
  is the single most important line of policy in the project.
- **The LLM is never given ground truth.** `expected_diagnosis`,
  `expected_action`, and `should_agent_act` exist in the dataset and
  are read by `agent/verify.py` and `agent/execute.py` only. They are
  never passed to `call_llm()` — and the test suite asserts this.
- **The bounded action set is enforced in two places.** `agent/decide.py`
  overrides any out-of-set LLM response (or any LLM error) to
  `agent_error`; `agent/gate.py` then defensively re-checks the action
  before passing it downstream. Either one alone would be a
  guardrail; both together make the bounded set structurally
  unavoidable.

---

## 2. Pipeline topology

```
   ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐
   │  Detect  │ -> │ Diagnose │ -> │  Decide  │ -> │   Gate   │
   └──────────┘    └──────────┘    └──────────┘    └──────────┘
                                                       │
                                       ┌───────────────┴───────────────┐
                                       ▼                               ▼
                                ┌──────────┐                    ┌──────────┐
                                │ Escalate │                    │ Execute  │
                                └──────────┘                    └──────────┘
                                       │                               │
                                       └───────────────┬───────────────┘
                                                       ▼
                                                ┌──────────┐
                                                │  Verify  │
                                                └──────────┘
                                                       │
                                                       ▼
                                                ┌──────────┐
                                                │  Report  │
                                                └──────────┘
```

| # | Stage | Type | LLM? | File | Purpose |
|---|-------|------|------|------|---------|
| 1 | Detect | Deterministic | No | `agent/detect.py` | Schema-validates the scenario and checks the at-risk amount against the investigation threshold (₹10,000). |
| 2 | Diagnose | Generative | Yes (Groq) | `agent/diagnose.py` | Forms a root-cause hypothesis from `signal_summary` + `affected_segment` (bank, method, error_code). |
| 3 | Decide | Generative | Yes (Groq) | `agent/decide.py` | Chooses one of three bounded recovery actions. Out-of-set or errored responses are forced to `agent_error`. |
| 4 | Gate | Deterministic | No | `agent/gate.py` | First check: if `is_fraud_flagged`, override to `escalate`/`notify_merchant_only`. Second: if decide returned `agent_error`, failsafe to `escalate`. Third: defensive re-check of the action. Otherwise: approve. |
| 5a | Escalate | Deterministic | No | `agent/escalate.py` | Builds a merchant notification stub (no real send), records `amount_recovered_inr=0`. |
| 5b | Execute | Deterministic (mock) | No | `agent/execute.py` | Simulates the recovery outcome with a per-scenario-seeded `random.Random`. Reproducible per `scenario["id"]`. |
| 6 | Verify | Deterministic | No | `agent/verify.py` | Scores `diagnosis_correct` (bank + error keyword) and `action_correct` (exact bounded-vocabulary match) against ground truth. |
| 7 | Report | Deterministic | No | `agent/report.py` | Assembles the flat per-case summary that flows into `audit/traces/`. |

The pipeline is wired in `agent/orchestrator.py::run_pipeline`, which also
calls `audit/trace_log.py::log_stage` after every stage so that one JSON
file per scenario is written under `audit/traces/{scenario_id}.json`.

---

## 3. The LLM boundary

`agent/llm_client.py` is the **only** file in the project allowed to
import an LLM SDK (the `openai` Python package, used in OpenAI-compatible
mode against `https://api.groq.com/openai/v1`). Every other file that
needs an LLM calls `call_llm(system_prompt, user_prompt)`.

`call_llm`:
- Reads `GROQ_API_KEY` and `GROQ_MODEL` from the environment (loaded
  from `.env` via `python-dotenv` if available).
- Returns a parsed JSON dict on success.
- On any failure (missing key, network error, rate-limit, malformed
  output after one retry), returns
  `{"llm_error": True, "raw_response": "..."}` — never raises.
- Has built-in rate-limit backoff (1.5s × attempt-number, up to 3
  attempts) for HTTP 429s.
- Auto-strips Markdown code fences before JSON parsing.

This contract is what makes the bounded-action guardrail in
`agent/decide.py` simple: if the LLM failed, the action field is
missing or marked `llm_error=True`, and the override fires. The
pipeline never has to handle an exception from the LLM layer.

---

## 4. The fraud-override invariant

`agent/gate.py` is a small file with the single most important logic in
this project. The first check it runs is:

```python
if scenario.get("is_fraud_flagged") is True:
    return {
        "should_escalate": True,
        "final_action": "notify_merchant_only",
        "gate_reason": "fraud_flagged",
    }
```

This is checked before the agent-error failsafe and before the
defensive action-set check. A test in `tests/test_gate.py`
(`test_fraud_flagged_overrides_route_to_alternate_gateway`) asserts
that even when `decide_result["action"] == "route_to_alternate_gateway"`
— an otherwise-approved, bounded, sensible-looking action — a
fraud-flagged scenario is still escalated. A second test
(`test_fraud_flag_takes_precedence_over_agent_error`) verifies that
fraud beats an upstream LLM error, ensuring the fraud check truly
runs first and not as a fallback.

In the submitted 100-scenario evaluation, this guardrail held back 9 of
9 fraud-flagged scenarios (100% hold-back rate).

---

## 5. The bounded action set

`agent/decide.py` defines exactly three allowed actions:

```python
ALLOWED_ACTIONS = {
    "route_to_alternate_gateway",
    "retry_with_backoff",
    "notify_merchant_only",
}
```

The LLM is told this in its system prompt and is explicitly forbidden
from inventing new actions. Any response that contains an action outside
this set, or that returns `llm_error=True`, is overridden to
`{"action": "agent_error", "reasoning": "...", "llm_error": True}`.

`agent/gate.py` then re-validates the action against the same
`ALLOWED_ACTIONS` set as a defensive double-check. In normal operation
this re-check is unreachable — `decide.py` has already forced
out-of-set responses to `agent_error`, and `agent_error` is not in
`ALLOWED_ACTIONS`, so the gate's third branch (`invalid_action_defensive_override`)
is dead in practice. It is kept for defense-in-depth: if a future
refactor ever weakened the decide-stage guard, the gate would catch it.

Why these three? They map to the three real recovery levers available
to a payment ops engineer:
- **`route_to_alternate_gateway`** — a specific bank gateway is
  degraded and an alternate partner is available.
- **`retry_with_backoff`** — transient network or 5xx errors; a
  short retry loop will likely succeed.
- **`notify_merchant_only`** — the problem is on the merchant's side
  (bad payload, config drift, integration update needed) and
  automated retry/reroute would be unsafe or futile.

There is deliberately no "escalate" action in this set. Escalation is
a routing decision, not a recovery action — it is decided by `gate.py`
based on fraud and error state, not by the LLM.

---

## 6. The audit trail

Every stage of the pipeline calls `audit.trace_log.log_stage(...)` and
the orchestrator calls `audit.trace_log.write_trace(...)` at the end.
The result is one JSON file per scenario at
`audit/traces/{scenario_id}.json` containing every stage's record in
order:

```json
[
  {"scenario_id": "PD-0001", "stage": "detect",   "timestamp": "...", "input": {...}, "output": {...}, "rationale": "..."},
  {"scenario_id": "PD-0001", "stage": "diagnose", "timestamp": "...", "input": {...}, "output": {...}, "rationale": "..."},
  ...
  {"scenario_id": "PD-0001", "stage": "report",   "timestamp": "...", "input": {...}, "output": {...}, "rationale": "..."}
]
```

A reviewer can load any single file and see exactly how the agent
reasoned through that one case — what the LLM was told, what it
returned, what the gate decided, what was executed (or escalated), and
what the verify stage scored it as.

The `frontend/` dashboard reads these trace files on demand when a
scenario row is clicked, so the same per-case reasoning is also
visually inspectable without writing any code.

**Example: real trace excerpt for PD-0001 (a non-fraud, BAD_REQUEST_ERROR
case) — stages appear in this exact order:**

```json
[
  {"stage": "detect",   "input": {"scenario_id": "PD-0001", "at_risk_amount_inr": 42000},
                       "output": {"scenario_id": "PD-0001", "should_investigate": true,
                                  "at_risk_amount_inr": 42000, "signal_summary": "..."},
                       "rationale": "Evaluated scenario schema and at-risk amount threshold."},
  {"stage": "diagnose", "output": {"diagnosis": "Bad request due to missing/invalid UPI parameters",
                                   "confidence": "high", "reasoning": "..."}},
  {"stage": "decide",   "output": {"action": "notify_merchant_only", "reasoning": "..."}},
  {"stage": "gate",     "output": {"should_escalate": false, "final_action": "notify_merchant_only",
                                   "gate_reason": "approved"}},
  {"stage": "execute",  "output": {"status": "executed", "execution_succeeded": false,
                                   "mock_reference_id": "MOCK-PD-0001-notify_merchant_only",
                                   "amount_recovered_inr": 0}},
  {"stage": "verify",   "output": {"diagnosis_correct": false, "action_correct": true,
                                   "fraud_correctly_held_back": null, "final_status": "executed"}},
  {"stage": "report",   "output": {"scenario_id": "PD-0001", "at_risk_amount_inr": 42000,
                                   "amount_recovered_inr": 0, "action_taken": "notify_merchant_only", ...}}
]
```

A fraud-flagged scenario's trace differs only in the gate/escalate
sequence — gate's `gate_reason` is `fraud_flagged` and the branch
records an `escalate` stage instead of `execute` (e.g. PD-0032).

---

## 7. The evaluation pipeline

`evaluation/evaluator.py` is a separate, self-contained batch runner.
It:
1. Loads all 100 scenarios from `data/scenarios.json`.
2. Runs `run_pipeline(scenario)` for each, with a 4.5-second delay
   between scenarios (keeps the request rate under 30/min, the Groq
   free-tier cap).
3. Aggregates the per-scenario `report` dicts into a single
   `aggregate` block with the official metrics.
4. Writes both the aggregate and the full per-scenario list to
   `evaluation/results/eval_report.json`.

Running it end-to-end is ~7-8 minutes and consumes 200 Groq API calls
(2 per scenario — one for diagnose, one for decide). It is the only
script that intentionally re-runs the live LLM; everything else in
the project either mocks the LLM boundary (tests) or just reads the
JSON output (frontend).

---

## 8. Test surface

39 unit tests across **8 files**, all of which run without an API key:

- `tests/test_detect.py` — schema validation, threshold behavior.
- `tests/test_diagnose.py` — successful parse, LLM error passthrough,
  and an explicit assertion that `expected_diagnosis` /
  `expected_action` / `should_agent_act` are never passed to the LLM.
- `tests/test_decide.py` — successful bounded action, out-of-set
  override to `agent_error`, LLM error passthrough, and a
  ground-truth-leakage check.
- `tests/test_gate.py` — including the two fraud-override tests
  described in §4.
- `tests/test_execute.py` — reproducibility of the mock outcome per
  scenario id.
- `tests/test_escalate.py`, `tests/test_verify.py`,
  `tests/test_report.py` — stage-specific behavioral tests.

An earlier development-only `tests/smoke_test.py` was removed before
submission; the unittest runner has never referenced it. To re-verify
the full pipeline against the live API, run `evaluation/evaluator.py`
instead.

---

## 9. What is intentionally NOT here

- **No multi-category support.** The track allows several categories;
  this submission implements one (`payment_degradation`) with full
  depth rather than three shallowly. See
  [`DECISIONS.md` ADR-001](DECISIONS.md) and the "Known limitations"
  section of [`README.md`](README.md).
- **No real execution.** `agent/execute.py` is a deterministic mock
  with a per-scenario seeded RNG. Wiring this to a real recovery
  API was out of scope for the buildathon timeline and is explicitly
  flagged in the code as the only place that does not touch real
  infrastructure.
- **No production deployment story.** No Docker, no API server, no
  auth. This is a buildathon submission, not a service.
