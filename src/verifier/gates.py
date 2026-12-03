"""Deterministic verification gates for cross-family multi-API LLM pipelines."""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass
from typing import Any

CLAIM_LINE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?(C\d{2})(?:\*\*)?\s*\|\s*(.+)$", re.MULTILINE)
ANCHOR_RE = re.compile(r"(\[?R\d{2}\]?|FILE:|REF:|T3|MATH)", re.IGNORECASE)
MODEL_IDENTITY_RE = re.compile(
    r"\b(N2a|N2b|scout_orthodox|scout_heterodox|Gemini|Nemotron|Mistral|Claude|GPT-?\d*)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AuditSummary:
    status: str
    degraded_reasons: tuple[str, ...]
    covered_claims: tuple[str, ...]
    missing_claims: tuple[str, ...]
    report_sha256: str


def sha256_text(text: str) -> str:
    """Return hex SHA-256 digest of UTF-8 text for provenance manifests."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def assert_no_literal_prefill(messages: list[dict[str, str]]) -> None:
    """Enforce standard system/user turn discipline (no trailing assistant prefill)."""
    if messages and messages[-1].get("role") == "assistant":
        raise ValueError("HARD_INVARIANT_VIOLATION: trailing assistant prefill is forbidden.")


def anonymize_claim(text: str) -> str:
    """Strip scout/model provenance markers so downstream falsifiers evaluate claims blindly."""
    return MODEL_IDENTITY_RE.sub("[REDACTED]", text.strip())


def build_blind_claim_pool(
    primary_scout_text: str,
    secondary_scout_text: str | None = None,
    seed: int = 42,
) -> tuple[str, list[dict[str, Any]], int]:
    """
    Extract C## claims from parallel scouts, anonymize model identity, flag unanchored
    secondary claims, and deterministically shuffle them before blind falsification.
    """
    raw_items: list[dict[str, Any]] = []
    unanchored_count = 0

    for source_label, text in [("primary", primary_scout_text), ("secondary", secondary_scout_text or "")]:
        for orig_id, body in CLAIM_LINE_RE.findall(text):
            cleaned = anonymize_claim(body)
            is_anchored = bool(ANCHOR_RE.search(cleaned))
            if source_label == "secondary" and not is_anchored:
                unanchored_count += 1
                cleaned += " [G1_WARNING: UNANCHORED_CLAIM]"
            raw_items.append(
                {
                    "source": source_label,
                    "orig_id": orig_id,
                    "anchored": is_anchored,
                    "body": cleaned,
                }
            )

    if not raw_items:
        fallback = [{"unified_id": "C01", "source": "gate", "orig_id": "C01", "anchored": True, "body": "No structured C## claims emitted."}]
        return "C01 | GAP | No structured C## claims emitted.", fallback, 0

    rng = random.Random(seed)
    rng.shuffle(raw_items)

    lines: list[str] = []
    unified: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items, 1):
        uid = f"C{idx:02d}"
        entry = {"unified_id": uid, **item}
        unified.append(entry)
        lines.append(f"{uid} | {entry['body']}")

    return "\n".join(lines), unified, unanchored_count


def check_falsifier_coverage(
    unified_claims: list[dict[str, Any]],
    falsifier_output: str,
) -> tuple[list[str], list[str]]:
    """Verify that the blind falsifier evaluated 100% of shuffled C## claim IDs."""
    expected = [item["unified_id"] for item in unified_claims]
    found = set(re.findall(r"\b(C\d{2})\b", falsifier_output))
    covered = [cid for cid in expected if cid in found]
    missing = [cid for cid in expected if cid not in found]
    return covered, missing


def evaluate_fail_closed(
    node_results: dict[str, dict[str, Any]],
    unified_claims: list[dict[str, Any]],
    falsifier_output: str,
    report_text: str,
) -> AuditSummary:
    """
    Fail-closed gate: stamps PASS only if all core nodes finished with finish_reason == 'stop',
    cross-family independence holds (N3 != N2a, N4 != N3), and N3 covered 100% of C## claims.
    """
    reasons: list[str] = []
    for node_id in ("N2a", "N3", "N4"):
        res = node_results.get(node_id, {})
        if res.get("finish_reason") != "stop" or res.get("status") != "OK":
            reasons.append(f"{node_id}_INCOMPLETE({res.get('status')}/{res.get('finish_reason')})")

    fam_n2a = node_results.get("N2a", {}).get("family")
    fam_n3 = node_results.get("N3", {}).get("family")
    fam_n4 = node_results.get("N4", {}).get("family")

    if fam_n2a and fam_n3 and fam_n2a == fam_n3:
        reasons.append(f"FAMILY_COLLISION(N3==N2a=={fam_n3})")
    if fam_n3 and fam_n4 and fam_n3 == fam_n4:
        reasons.append(f"FAMILY_COLLISION(N4==N3=={fam_n4})")

    covered, missing = check_falsifier_coverage(unified_claims, falsifier_output)
    if missing:
        reasons.append(f"DROPPED_CLAIMS({','.join(missing)})")

    return AuditSummary(
        status="PASS" if not reasons else "DEGRADED",
        degraded_reasons=tuple(reasons),
        covered_claims=tuple(covered),
        missing_claims=tuple(missing),
        report_sha256=sha256_text(report_text),
    )
