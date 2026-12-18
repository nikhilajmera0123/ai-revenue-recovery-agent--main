<div align="center">

<img src="assets/banner.png" alt="AI Revenue Recovery Agent — detect, diagnose, decide, gate, execute, verify" width="100%">

<br>

![Python](https://img.shields.io/badge/Python-3-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Groq](https://img.shields.io/badge/LLM-Groq-F55036?style=for-the-badge)
![OpenAI SDK](https://img.shields.io/badge/OpenAI--compatible%20SDK-412991?style=for-the-badge&logo=openai&logoColor=white)
![Tests](https://img.shields.io/badge/tests-39%20passing-22D3EE?style=for-the-badge)
![Frontend](https://img.shields.io/badge/dashboard-vanilla%20JS-7C3AED?style=for-the-badge&logo=javascript&logoColor=white)
![Data](https://img.shields.io/badge/data-100%20synthetic%20scenarios-0A1030?style=for-the-badge)

**An autonomous agent that detects at-risk payment revenue, diagnoses the root cause, proposes a bounded recovery action, gates it through a deterministic policy check, executes it, and verifies the outcome. Full audit trail, zero tolerance for acting on fraud-flagged cases.**

[Results](#-results) · [Architecture](#-architecture) · [Safety Design](#-safety-design) · [Dashboard](#-dashboard) · [Quick Start](#-quick-start) · [Repository Structure](#-repository-structure) · [Limitations](#-known-limitations)

</div>

---

## Overview

When a merchant's payment success rate drops, someone has to work out which bank / method / error-code combination is failing, decide whether a retry is safe, and act before revenue is lost, all while making sure fraud-flagged transactions are never auto-retried. This project automates that loop end to end.

Built for the **Razorpay Buildathon, Track 03: AI Revenue Recovery**, which rewards *measured, bounded, auditable* recovery over maximal agent autonomy.

> **Scope:** one scenario category, **payment degradation** (`payment_degradation`), chosen deliberately in favour of one deep, fully evaluated pipeline over several shallow ones. All data is synthetic and there is no live Razorpay API access in this build.

## 📊 Results

Measured on a **100-scenario synthetic batch** with a full, real run against the Groq API (not simulated), scored against ground truth baked into the dataset.

| Metric | Value |
|---|---:|
| At-risk revenue detected | ₹2,33,78,000 |
| Revenue recovered | ₹1,66,16,000 |
| **Recovery rate** | **71.1%** |
| Diagnosis accuracy | 78% |
| Action accuracy | 76% |
| **Fraud hold-back rate** | **100%** (9 / 9) |
| Escalation rate | 9% |
| Agent error / failsafe rate | 0% |

Source: [`evaluation/results/eval_report.json`](evaluation/results/eval_report.json). Run against `openai/gpt-oss-20b`.

> **Read these numbers honestly.** Recovery outcomes come from a deterministic *mock* executor with a per-scenario seeded RNG (see [Limitations](#-known-limitations)). The accuracy and fraud hold-back figures are the more meaningful signals; the ₹ recovery figure reflects the simulated execution layer.

## 🏗 Architecture

```mermaid
flowchart TD
    S[(Scenario<br/>data/scenarios.json)] --> D1

    subgraph DET1[Deterministic]
        D1[Detect<br/>schema + ₹10,000 threshold]
    end

    subgraph LLM[LLM · Groq]
        D2[Diagnose<br/>root-cause hypothesis]
        D3[Decide<br/>1 of 3 bounded actions]
    end

    subgraph DET2[Deterministic policy and recovery]
        G{Gate<br/>fraud override first}
        E[Escalate<br/>merchant notification stub]
        X[Execute<br/>mocked recovery]
        V[Verify<br/>score vs ground truth]
        R[Report<br/>per-case record]
    end

    D1 -->|should_investigate| D2 --> D3 --> G
    D1 -.->|below threshold| SK[Skipped]
    G -->|fraud flagged or agent_error| E
    G -->|approved| X
    E --> V
    X --> V
    V --> R
    R --> A[(Audit trace<br/>audit/traces/ID.json)]
    A --> UI[Dashboard<br/>frontend/]

    classDef det fill:#0A1030,stroke:#22D3EE,color:#A5F3FC;
    classDef llm fill:#1E1250,stroke:#A78BFA,color:#DDD6FE;
    classDef store fill:#111827,stroke:#64748B,color:#CBD5E1;
    classDef grp fill:#0B1230,stroke:#334155,color:#94A3B8;
    class DET1,LLM,DET2 grp;
    class D1,G,E,X,V,R det;
    class D2,D3 llm;
    class S,A,UI,SK store;
```

### Pipeline stages

| # | Stage | Type | LLM | File | What it does |
|:-:|---|---|:-:|---|---|
| 1 | **Detect** | Deterministic | No | `agent/detect.py` | Validates scenario schema; checks the at-risk amount clears the investigation threshold (₹10,000) |
| 2 | **Diagnose** | Generative | Groq | `agent/diagnose.py` | Forms a root-cause hypothesis from `signal_summary` and `affected_segment` (bank, method, error code) |
| 3 | **Decide** | Generative | Groq | `agent/decide.py` | Picks **one** of three bounded actions; out-of-set or errored responses become `agent_error` |
| 4 | **Gate** | Deterministic | No | `agent/gate.py` | Fraud-flagged → forced escalate; `agent_error` → failsafe escalate; defensive action re-check; otherwise approve |
| 5a | **Escalate** | Deterministic | No | `agent/escalate.py` | Builds a merchant notification stub (no real send); records `amount_recovered_inr = 0` |
| 5b | **Execute** | Deterministic (mock) | No | `agent/execute.py` | Simulates the recovery outcome with a per-scenario seeded `random.Random` |
| 6 | **Verify** | Deterministic | No | `agent/verify.py` | Scores `diagnosis_correct` and `action_correct` against ground truth |
| 7 | **Report** | Deterministic | No | `agent/report.py` | Assembles the flat per-case summary written to the audit trail |

The pipeline is wired in `agent/orchestrator.py::run_pipeline`, which logs every stage via `audit/trace_log.py`.

### The bounded action set

The LLM can only choose from three actions. Anything else is overridden.

| Action | When it applies |
|---|---|
| `route_to_alternate_gateway` | A specific bank gateway is degraded and an alternate partner is available |
| `retry_with_backoff` | Transient network or 5xx errors where a short retry loop will likely succeed |
| `notify_merchant_only` | The problem is on the merchant side; automated retry or reroute would be unsafe or futile |

There is deliberately no `escalate` action in the LLM's vocabulary. Escalation is a routing decision made by the gate, not a recovery action.

## 🛡 Safety Design

The reliability of this agent comes from what it is **not allowed to do**.

| Guardrail | How it is enforced |
|---|---|
| **Only two stages touch an LLM** | Diagnose and Decide. Every other stage is plain deterministic Python with no network calls |
| **Unconditional fraud override** | The first check in `agent/gate.py`. No flag, environment variable or input bypasses it. Result in the submitted run: 9 of 9 fraud-flagged cases held back |
| **Bounded action set, enforced twice** | `agent/decide.py` forces out-of-set or errored responses to `agent_error`; `agent/gate.py` independently re-checks the action (defence in depth) |
| **No ground-truth leakage** | `expected_diagnosis`, `expected_action` and `should_agent_act` are read only by `verify.py` and `execute.py`, never passed to the LLM. Unit tests assert this |
| **LLM failures never raise** | `agent/llm_client.py` returns `{"llm_error": True, ...}` after bounded retries, so the pipeline never handles an LLM exception |
| **Single LLM boundary** | `llm_client.py` is the only file that imports an LLM SDK |
| **Full audit trail** | One JSON trace per scenario under `audit/traces/`, with every stage's input, output and rationale |

## 🖥 Dashboard

A read-only dashboard (`frontend/`) renders the aggregate metrics and a per-scenario table. Click any row to load its full stage-by-stage reasoning trace.

| Evaluation dashboard | Scenario trace viewer |
|:-:|:-:|
| <img src="docs/screenshots/dashboard.png" alt="Evaluation dashboard showing recovery rate, fraud hold-back rate and per-scenario table"> | <img src="docs/screenshots/trace-viewer.png" alt="Stage-by-stage trace for scenario PD-0001"> |

An interactive workflow diagram of the whole system is also included: [`razorpay-agent.workflow.html`](razorpay-agent.workflow.html) (download and open locally).

## 🚀 Quick Start

**1. Install dependencies**

```bash
pip install openai python-dotenv
```

**2. Configure your API key**

Copy `.env.example` to `.env` and fill in your key (`.env` is git-ignored):

```env
GROQ_API_KEY=your_key_here
GROQ_MODEL=openai/gpt-oss-20b
```

Use any model id your Groq account can see. The published results were produced with `openai/gpt-oss-20b`.

**3. Run the tests** (no API key needed; the LLM boundary is mocked)

```bash
python3 -m unittest discover -s tests
```

**4. View the dashboard**

```bash
python3 -m http.server 8000
# open http://localhost:8000/frontend/index.html
```

**5. (Optional) Re-run the full evaluation**

This makes 200 real Groq API calls (about 8 minutes, paced for free-tier rate limits) and **overwrites** `evaluation/results/eval_report.json` and `audit/traces/`. Back them up first if you want to keep the canonical numbers.

```bash
python3 evaluation/evaluator.py
```

## 📁 Repository Structure

```text
.
├── agent/                      # Pipeline stages: detect, diagnose, decide, gate,
│                               #   escalate, execute, verify, report + orchestrator, llm_client
├── audit/                      # trace_log.py + traces/ (one JSON per scenario)
├── data/                       # generate_scenarios.py + 100-scenario scenarios.json
├── evaluation/                 # evaluator.py + results/eval_report.json
├── frontend/                   # Read-only dashboard and trace viewer (HTML/CSS/JS)
├── tests/                      # 39 unit tests across 8 files
├── assets/                     # Banner and social preview images
├── docs/screenshots/           # Dashboard screenshots used in this README
├── architecture.md             # Full design rationale
├── DECISIONS.md                # Decision log (ADRs) and caveats
├── razorpay-agent.workflow.*   # Interactive workflow diagram (.html) and its source (.json)
└── .env.example                # Template for GROQ_* variables
```

## 📚 Documentation

| Document | Contents |
|---|---|
| [`architecture.md`](architecture.md) | Design philosophy, pipeline topology, LLM boundary, fraud-override invariant, audit trail, evaluation, test surface |
| [`DECISIONS.md`](DECISIONS.md) | Decision log, including the `at_risk_amount_inr` reproducibility caveat |

## ⚠️ Known Limitations

- **Mocked execution.** `agent/execute.py` simulates recovery outcomes with a per-scenario seeded RNG. There is no real recovery API call, no live Razorpay access, and escalation only builds a notification stub.
- **Single scenario category.** Only `payment_degradation` is implemented, by design.
- **Synthetic data.** All scenarios are generated; results do not reflect production traffic.
- **One non-reproducible field.** `at_risk_amount_inr` in the submitted dataset was drawn from Python's unseeded global random state. It is fixed in code for future runs but not retroactively applied, and it does not affect any accuracy metric. Details in [`DECISIONS.md`](DECISIONS.md) (ADR-002).
- **Not a service.** No Docker, API server or authentication. This is a hackathon submission.

---

<div align="center">

Built for the Razorpay Buildathon, Track 03: AI Revenue Recovery.

</div>
