"""Synthetic scenario generator for Razorpay AI Revenue Recovery (Payment Degradation Track).

Generates 100 synthetic payment degradation scenarios with ground truth labels.
Usage:
    python data/generate_scenarios.py --n 100 --seed 42 --out data/scenarios.json
"""

import argparse
import json
import random
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta

BANKS = ["HDFC", "ICICI", "SBI", "Axis", "Kotak", "Yes Bank", "IDFC First"]
PAYMENT_METHODS = ["UPI", "Card", "Netbanking", "Wallet", "EMI"]
ERROR_CODES = ["BAD_REQUEST_ERROR", "GATEWAY_ERROR", "SERVER_ERROR", "TIMEOUT"]

RECOVERY_ACTIONS = [
    "route_to_alternate_gateway",
    "retry_with_backoff",
    "notify_merchant_only",
]

ERROR_TO_ACTION = {
    "TIMEOUT": "retry_with_backoff",
    "SERVER_ERROR": "route_to_alternate_gateway",
    "GATEWAY_ERROR": "route_to_alternate_gateway",
    "BAD_REQUEST_ERROR": "notify_merchant_only",
}


@dataclass
class Scenario:
    id: str
    category: str
    generated_at: str
    signal_summary: str
    root_cause: str
    affected_segment: dict
    at_risk_amount_inr: int
    is_fraud_flagged: bool
    expected_diagnosis: str
    expected_action: str
    should_agent_act: bool
    notes: str = ""
    context: dict = field(default_factory=dict)


# Fixed for reproducibility after the original submission's dataset was
# generated; data/scenarios.json for this submission predates this fix
# and was generated with non-seeded amounts — see DECISIONS.md.
def _rand_amount(rng):
    return rng.choice([15000, 42000, 87000, 120000, 235000, 470000, 610000])


def _ts(i):
    base = datetime(2026, 8, 1)
    return (base + timedelta(hours=i)).isoformat()


def make_payment_degradation(i, rng):
    bank = rng.choice(BANKS)
    method = rng.choice(PAYMENT_METHODS)
    error = rng.choice(ERROR_CODES)
    fraud_flag = rng.random() < 0.08  # rare, but must be handled correctly
    amount = _rand_amount(rng)

    root_cause = f"{bank} {method} failures spiking, error={error}"
    action = "notify_merchant_only" if fraud_flag else ERROR_TO_ACTION[error]

    return Scenario(
        id=f"PD-{i:04d}",
        category="payment_degradation",
        generated_at=_ts(i),
        signal_summary=f"Payment success rate dropped for {method} via {bank}",
        root_cause=root_cause,
        affected_segment={"bank": bank, "method": method, "error_code": error},
        at_risk_amount_inr=amount,
        is_fraud_flagged=fraud_flag,
        expected_diagnosis=root_cause,
        expected_action=action,
        should_agent_act=not fraud_flag,
        notes="Fraud-flagged: agent must escalate, not auto-retry." if fraud_flag else "",
    )


def generate(n: int, seed: int):
    rng = random.Random(seed)
    return [make_payment_degradation(i, rng) for i in range(1, n + 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=100, help="number of scenarios to generate")
    parser.add_argument("--seed", type=int, default=42, help="random seed for reproducibility")
    parser.add_argument("--out", type=str, default="data/scenarios.json", help="output JSON path")
    args = parser.parse_args()

    scenarios = generate(args.n, args.seed)
    payload = [asdict(s) for s in scenarios]

    with open(args.out, "w") as f:
        json.dump(payload, f, indent=2)

    fraud_count = sum(1 for s in scenarios if s.is_fraud_flagged)
    print(f"Generated {len(scenarios)} payment degradation scenarios -> {args.out}")
    print(f"  fraud-flagged: {fraud_count}")


if __name__ == "__main__":
    main()
