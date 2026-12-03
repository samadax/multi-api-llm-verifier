"""Deterministic unit tests for multi-api-llm-verifier gates."""

import pytest

from verifier import (
    anonymize_claim,
    assert_no_literal_prefill,
    build_blind_claim_pool,
    check_falsifier_coverage,
    evaluate_fail_closed,
    sha256_text,
)


def test_anonymize_strips_model_and_scout_markers():
    raw = "N2a (Gemini) and N2b Nemotron agree with Mistral on latency."
    cleaned = anonymize_claim(raw)
    assert "N2a" not in cleaned
    assert "Gemini" not in cleaned
    assert "Nemotron" not in cleaned
    assert "Mistral" not in cleaned
    assert "[REDACTED]" in cleaned


def test_forbid_literal_assistant_prefill():
    with pytest.raises(ValueError, match="HARD_INVARIANT_VIOLATION"):
        assert_no_literal_prefill([{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Sure:"}])
    assert_no_literal_prefill([{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}])


def test_blind_pool_shuffles_and_flags_unanchored_secondary():
    n2a = "C01 | FACT | API latency is 42 ms | REF:[R01]\nC02 | FACT | Schema passes | FILE:spec.json"
    n2b = "C01 | HYP | Speculative claim without anchor\nC02 | RISK | Timeout edge case | REF:[R02]"
    pool, unified, unanchored = build_blind_claim_pool(n2a, n2b, seed=42)
    assert len(unified) == 4
    assert unanchored == 1
    assert "[G1_WARNING: UNANCHORED_CLAIM]" in pool


def test_fail_closed_pass_and_degraded_modes():
    unified = [{"unified_id": "C01"}, {"unified_id": "C02"}]
    nodes_ok = {
        "N2a": {"status": "OK", "finish_reason": "stop", "family": "google_gemini"},
        "N3": {"status": "OK", "finish_reason": "stop", "family": "us_nvidia"},
        "N4": {"status": "OK", "finish_reason": "stop", "family": "europe_mistral"},
    }
    res_pass = evaluate_fail_closed(nodes_ok, unified, "C01 | HOLD\nC02 | KILL", "report body")
    assert res_pass.status == "PASS"
    assert res_pass.missing_claims == ()
    assert res_pass.report_sha256 == sha256_text("report body")

    # Dropping C02 must trigger DEGRADED
    res_drop = evaluate_fail_closed(nodes_ok, unified, "C01 | HOLD", "report body")
    assert res_drop.status == "DEGRADED"
    assert res_drop.missing_claims == ("C02",)

    # Family collision N3 == N2a must trigger DEGRADED
    nodes_collide = dict(nodes_ok, N3={"status": "OK", "finish_reason": "stop", "family": "google_gemini"})
    res_col = evaluate_fail_closed(nodes_collide, unified, "C01 | HOLD\nC02 | HOLD", "report body")
    assert res_col.status == "DEGRADED"
    assert any("FAMILY_COLLISION" in r for r in res_col.degraded_reasons)


def test_coverage_checker():
    covered, missing = check_falsifier_coverage([{"unified_id": "C01"}, {"unified_id": "C02"}], "Evaluated C01 only.")
    assert covered == ["C01"]
    assert missing == ["C02"]
