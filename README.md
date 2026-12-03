# Multi-API LLM Verifier

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

A **fail-closed, cross-family multi-API LLM verification framework** designed to eliminate single-model confirmation bias, silent output truncation, and unanchored hallucinations.

## Architecture

```mermaid
flowchart LR
    In["Raw Context & Spec"] --> N2a["N2a Primary Scout (Family A)"]
    In --> N2b["N2b Heterodox Scout (Family B)"]
    N2a --> G1["G1 Blind Anonymizer & Deterministic Shuffler"]
    N2b --> G1
    G1 --> N3["N3 Blind Adversarial Falsifier (Family != N2a)"]
    N3 --> N4["N4 Dialectical Resolver (Family != N3)"]
    N4 --> G0["G0 Fail-Closed Gate: finish_reason + 100% C## Coverage + SHA-256"]
```

## Core Invariants

1. **Cross-Family Independence:** Enforces `family(N3) != family(N2a)` and `family(N4) != family(N3)` to prevent correlated model blind spots.
2. **Blind Claim Evaluation (`G1`):** Strips model/scout origin strings and deterministically shuffles claims (`seed=42`) before falsification. Unanchored secondary claims are explicitly flagged.
3. **Zero Silent Truncation:** Streams over SSE (`stream=True`), verifies `finish_reason == "stop"`, and retries once with doubled `max_tokens` on `length` truncation.
4. **Fail-Closed Provenance (`G0`):** Marks runs `DEGRADED` if any node truncates, collides on model family, or drops a single `C##` claim ID, and hashes the final report with SHA-256.

## Quickstart

```bash
uv venv
uv pip install -e ".[dev]"
uv run pytest -v
```
