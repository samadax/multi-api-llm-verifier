"""Runnable offline demo: demonstrates G1 blind claim shuffling & G0 fail-closed audit."""

from __future__ import annotations

import json

from verifier import build_blind_claim_pool, evaluate_fail_closed

PRIMARY_SCOUT_OUTPUT = """
C01 | FACT | Service p99 latency measured at 42 ms under 500 RPS | REF:[R01]
C02 | FACT | Schema validation rejects malformed payloads before DB write | FILE:validator.py
"""

SECONDARY_SCOUT_OUTPUT = """
C01 | RISK | Connection pool exhaustion occurs above 1,200 concurrent SSE streams | REF:[R02]
C02 | HYP  | Speculative claim without any source reference
"""

FALSIFIER_OUTPUT_COMPLETE = """
C01 | HOLD | Confirmed by benchmark log [R01].
C02 | HOLD | Verified in validator.py unit tests.
C03 | HOLD | Reproducible load-test bottleneck [R02].
C04 | KILL | Unanchored claim flagged by G1; no empirical evidence provided.
"""


def main() -> None:
    blind_pool, unified_claims, unanchored = build_blind_claim_pool(
        PRIMARY_SCOUT_OUTPUT, SECONDARY_SCOUT_OUTPUT, seed=42
    )
    print("=== 1. G1 BLIND SHUFFLED CLAIM POOL (sent to N3) ===")
    print(blind_pool)
    print(f"\nUnanchored secondary claims flagged: {unanchored}\n")

    nodes_independent = {
        "N2a": {"status": "OK", "finish_reason": "stop", "family": "google_gemini"},
        "N3": {"status": "OK", "finish_reason": "stop", "family": "us_nvidia"},
        "N4": {"status": "OK", "finish_reason": "stop", "family": "europe_mistral"},
    }
    pass_result = evaluate_fail_closed(
        nodes_independent, unified_claims, FALSIFIER_OUTPUT_COMPLETE, report_text=FALSIFIER_OUTPUT_COMPLETE
    )
    print("=== 2. G0 FAIL-CLOSED AUDIT (Independent Families, 100% Coverage) ===")
    print(json.dumps(pass_result.__dict__, indent=2))

    # Demonstrate fail-closed protection when a model family collides or drops a claim
    nodes_colliding = dict(nodes_independent, N3={"status": "OK", "finish_reason": "stop", "family": "google_gemini"})
    degraded_result = evaluate_fail_closed(
        nodes_colliding, unified_claims, "C01 | HOLD\nC02 | HOLD", report_text="incomplete"
    )
    print("\n=== 3. G0 FAIL-CLOSED AUDIT (Simulated Family Collision + Dropped Claims) ===")
    print(json.dumps(degraded_result.__dict__, indent=2))


if __name__ == "__main__":
    main()
