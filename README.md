# AI Revenue Recovery Agent — Razorpay Buildathon, Track 03

An autonomous agent that detects at-risk payment revenue, diagnoses the root
cause, proposes a bounded recovery action, gates it through a deterministic
policy check, executes it, and verifies the outcome — with a full audit
trail and zero tolerance for acting on fraud-flagged cases.

**Result on a 100-scenario synthetic batch:**

| Metric | Value |
|---|---|
| At-risk revenue detected | ₹2,33,78,000 |
| Revenue recovered | ₹1,66,16,000 |
| Recovery rate | **71.1%** |
| Diagnosis accuracy | 78% |
| Action accuracy | 76% |
| Fraud hold-back rate | **100%** (9/9) |
| Agent error / failsafe rate | 0% |

Full architecture: [`architecture.md`](./architecture.md)
Design decisions and known limitations: [`DECISIONS.md`](./DECISIONS.md)

## The problem

When a merchant's payment success rate drops, someone has to manually
figure out which bank/method/error combination is failing, decide whether
it's safe to retry, and act before revenue is lost — all while making sure
fraud-flagged transactions are never auto-retried. This agent automates
that loop end to end.

## Scope

This submission is scoped to a single scenario category —
**payment degradation** (`payment_degradation`) — chosen deliberately over
building three shallow categories, in favor of one deep, fully-evaluated
pipeline. All data is fully synthetic; there is no live Razorpay API access
in this build.

## Pipeline

```
Detect → Diagnose → Decide → Gate → [Escalate | Execute → Verify → Report]
```

| Stage | Type | What it does |
|---|---|---|
| Detect | Deterministic | Validates scenario schema, checks at-risk amount clears investigation threshold |
| Diagnose | LLM (Groq) | Forms a root-cause hypothesis from bank/method/error segment data |
| Decide | LLM (Groq) | Chooses one action from a **bounded** set — never free-form |
| Gate | Deterministic | Fraud-flagged cases are **unconditionally** forced to escalate, overriding whatever Decide proposed |
| Escalate / Execute | Deterministic | Logs a merchant notification, or runs a mocked recovery action |
| Verify | Deterministic | Scores diagnosis/action correctness against ground truth |
| Report | Deterministic | Assembles the full per-case audit record |

Only Diagnose and Decide touch an LLM. Everything else — including the
fraud-override safety boundary — is deterministic code that cannot be
talked out of its behavior by a bad model response. This is a deliberate
design choice, not a limitation: it keeps the one part of the system that
can be wrong (the LLM) always overridable by a hard-coded policy check.

## Why this maps to Track 03

Track 03 rewards *measured, bounded, auditable* recovery — not maximal
agent autonomy. The numbers above come from a full, real run against the
Groq API (not simulated), scored against ground truth baked into the
synthetic dataset, with a complete audit trail per case.

## Repository structure

```
razorpay/
├── agent/              # Detect, Diagnose, Decide, Gate, Escalate, Execute, Verify, Report
├── audit/              # Structured audit trail (trace_log.py + traces/ per scenario)
├── data/               # Synthetic scenario generator + the 100-scenario dataset
├── evaluation/         # evaluator.py + the final eval_report.json
├── frontend/           # Read-only dashboard + per-scenario trace viewer
├── tests/              # 39 unit tests across 8 files
├── .env.example        # Template for the required GROQ_* env vars
├── .gitignore          # Excludes .env, __pycache__/, tool-internal dirs
├── README.md           # This file
├── architecture.md     # Full design rationale
└── DECISIONS.md        # Key decisions, including known limitations
```

## How to run

**1. Install dependencies**
```bash
pip install openai python-dotenv
```

**2. Set your API key**

Create a `.env` file in the repo root:
```
GROQ_API_KEY=your_key_here
GROQ_MODEL=openai/gpt-oss-20b
```
(Use any model id your Groq account can see — the results in this README
were produced against `openai/gpt-oss-20b`.)

**3. Run the tests** (no API key needed — these mock the LLM boundary)
```bash
python3 -m unittest discover -s tests
```

**4. View the results dashboard**
```bash
python3 -m http.server 8000
```
Then open <http://localhost:8000/frontend/index.html> — click any scenario
row to see its full stage-by-stage reasoning trace.

**5. (Optional) Re-run the full evaluation**

This makes 200 real Groq API calls (~8 minutes, paced to respect free-tier
rate limits) and **will overwrite** `evaluation/results/eval_report.json`
and `audit/traces/`. Back those up first if you want to keep the canonical
submitted numbers:
```bash
python3 evaluation/evaluator.py
```

## Known limitations

- `at_risk_amount_inr` in the submitted dataset was drawn from Python's
  unseeded global random state rather than the seeded generator — this has
  been fixed in code for future runs, but was not retroactively applied to
  avoid invalidating the already-verified results above. It does not affect
  any accuracy metric. Full details in `DECISIONS.md`.
- Scope is intentionally limited to one category (payment degradation) out
  of the several the track allows, in favor of full end-to-end depth and
  evaluation rigor over broader shallow coverage.
