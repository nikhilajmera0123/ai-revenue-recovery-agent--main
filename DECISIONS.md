# Architecture & Design Decisions (ADR Log)

> **Purpose:**
> Log every meaningful architectural and technical decision made across the project lifespan. Code shows *what* changed; this log explains *why*, what alternatives were evaluated, and what tradeoffs were accepted.

---

## Decision Index

| ID | Date | Decision Title | Status | Impact Area |
| :--- | :--- | :--- | :--- | :--- |
| [ADR-001](#adr-001-adoption-of-core-documentation-framework) | 2026-08-28 | Adoption of Core Documentation Framework | Accepted | System Architecture / Tooling |
| [ADR-002](#adr-002-at_risk_amount_inr-reproducibility-caveat) | 2026-08-29 | `at_risk_amount_inr` Reproducibility Caveat | Accepted | Data Generation |

---

## Decision Log

### ADR-001: Adoption of Core Documentation Framework

- **Date:** 2026-08-28
- **Status:** Accepted (Proposed / Accepted / Deprecated / Superseded)
- **Author:** System Team

#### 1. Context & Problem Statement
As codebase development progresses across independent AI sessions and human engineer handoffs, context loss ("session amnesia"), undocumented technical decisions, non-obvious code paths, and untraced bug fixes create significant technical debt and coordination overhead.

#### 2. Options Considered
- **Option A:** Rely on commit messages and PR descriptions alone.
  - *Cons:* Disconnected from immediate working context; difficult for AI agents and new contributors to parse quickly during code execution.
- **Option B:** Single monolithic `README.md` containing all project knowledge.
  - *Cons:* Quickly becomes bloated, obsolete, and difficult to keep current.
- **Option C (Chosen):** Structured 5-Pillar Core Documentation System:
  - `HANDOVER.md` (Continuity & living status)
  - `DECISIONS.md` (Rationale & Architectural Decision Records)
  - `COMMENTS.md` (Readability & intent-driven code comments standard)
  - `FLOW.md` (Execution flow & traceability)
  - `BUG.md` / `FEATURE.md` (Full-trace lifecycle tracking)

#### 3. Decision & Rationale
We chose **Option C** because it decouples distinct cognitive needs:
- `HANDOVER.md` enables zero-latency session restarts.
- `DECISIONS.md` prevents circular debates over established technical choices.
- `COMMENTS.md` ensures code is self-explaining where logic is non-obvious.
- `FLOW.md` makes cross-module data paths explicit.
- `BUG.md` / `FEATURE.md` provides definitive records of what was tried and verified.

#### 4. Tradeoffs Accepted
- **Maintenance Overhead:** Developers and AI agents must update relevant documentation files when introducing architectural changes or completing sessions.
- **Mitigation:** Rules embedded in agent instructions and clear, templated formats minimize overhead.

#### 5. Consequences & Follow-ups
- All future non-trivial design or library decisions must be added to this log using the ADR format defined in [docs/templates/ADR_TEMPLATE.md](file:///Users/nishantsanwaria/Downloads/razorpay/docs/templates/ADR_TEMPLATE.md).

### ADR-002: `at_risk_amount_inr` Reproducibility Caveat

- **Date:** 2026-08-29
- **Status:** Accepted
- **Author:** System Team

#### 1. Context & Problem Statement
The synthetic scenario generator (`data/generate_scenarios.py`) accepts a `--seed` argument and uses a seeded `random.Random` instance for every random draw — bank, method, error code, fraud flag, and (post-fix) amount. This makes the dataset fully reproducible from a known seed, which is important for evaluation and reviewer verification.

During final-submission polish, we discovered that `_rand_amount()` in the generator was using Python's *unseeded* global `random.choice` rather than the seeded `rng` instance passed into `make_payment_degradation()`. As a result, the `at_risk_amount_inr` field in this submission's `data/scenarios.json` was drawn from the process-global random state, not from the seed.

#### 2. Scope of Impact
- **Affected field:** `at_risk_amount_inr` only.
- **Fully reproducible (unchanged):** `id`, `category`, `generated_at`, `bank`, `method`, `error_code`, `is_fraud_flagged`, `expected_diagnosis`, `expected_action`, `should_agent_act`, `signal_summary`, `root_cause`, `affected_segment`, `notes`.
- **Does not affect any reported metric:** diagnosis accuracy, action accuracy, recovery rate, fraud hold-back rate, escalation rate, and agent-error failsafe rate all depend on diagnosis/action/ground-truth fields, never on the amount.

#### 3. Decision & Rationale
We chose to **fix the generator code for future use but not retroactively regenerate this submission's dataset** because:
- The existing `data/scenarios.json` and `evaluation/results/eval_report.json` have already been verified end-to-end (39/39 unit tests, 100-scenario evaluation run, traces persisted under `audit/traces/`). Regenerating would invalidate the submitted results without changing any reported accuracy metric.
- Forward-only fixes preserve the principle of least surprise: a reviewer reading the submitted artifacts and the fix in code can see exactly which field is non-reproducible and why it doesn't matter for the metrics.
- The fix is a one-line change (`rng.choice(...)` instead of `random.choice(...)`) and is annotated with a comment pointing to this ADR.

#### 4. Tradeoffs Accepted
- **Inconvenient reproducibility for one field:** A reviewer running `python data/generate_scenarios.py --n 100 --seed 42 --out /tmp/repro.json` will get a different `at_risk_amount_inr` distribution than the submitted `data/scenarios.json`. All other fields will match exactly. This is documented in the code comment above `_rand_amount()` and in this ADR.
- **Mitigation:** Every accuracy metric in `evaluation/results/eval_report.json` is computed from non-amount fields, so reproducibility of `at_risk_amount_inr` is not on the critical path for verification.

#### 5. Consequences & Follow-ups
- Any future regeneration of the dataset (e.g. for a v2 release) will use the fixed `_rand_amount(rng)` and be fully reproducible from `--seed` end to end.
- If reviewers need to re-verify the exact submitted `at_risk_amount_inr` values, they must read them from `data/scenarios.json` directly rather than regenerate from seed 42.
