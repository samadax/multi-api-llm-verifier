# Multi-API LLM Verifier

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Architecture: Fail-Closed](https://img.shields.io/badge/architecture-fail--closed-0F2540)

A **fail-closed, cross-family multi-API LLM verification engine** built in Python (`AsyncOpenAI`, SSE streaming, deterministic audit gates) to stop single-model sycophancy, silent output truncation, and unanchored hallucinations in high-stakes technical, regulatory, and strategic evaluations.

---

## Why This Exists

Standard single-LLM workflows fail silently in three predictable ways:
1. **Correlated Blind Spots:** Asking one model family to critique its own output reinforces the same training priors.
2. **Silent Truncation:** Long reasoning responses hit `finish_reason="length"` and quietly drop the last half of an audit.
3. **Unanchored Claims:** Models blend real evidence from attached files with plausible-sounding fabricated claims.

**Multi-API LLM Verifier** replaces single-model prompts with a **peer-adversarial graph** where independent model families extract, anonymize, shuffle, attack, and resolve claims under a deterministic **`G0` fail-closed gate**.

---

## Architecture

```mermaid
flowchart LR
    In["Raw Context & Spec Files"] --> N2a["N2a Primary Scout (Family A)"]
    In --> N2b["N2b Heterodox / Omission Scout (Family B)"]
    N2a --> G1["G1 Blind Anonymizer & Deterministic Shuffler (seed=42)"]
    N2b --> G1
    G1 --> N3["N3 Blind Adversarial Falsifier (Family != N2a)"]
    N3 --> N4["N4 Dialectical Resolver (Family != N3)"]
    N4 --> G0["G0 Fail-Closed Gate: finish_reason=='stop' + 100% C## Coverage + SHA-256"]
```

### Non-Negotiable Engineering Invariants
- **Cross-Family Independence:** Enforces `family(N3) != family(N2a)` and `family(N4) != family(N3)`. Any family collision automatically stamps the run `DEGRADED`.
- **Blind Claim Anonymization (`G1`):** Strips model/scout origin names (`N2a`, `Gemini`, `Nemotron`, `Mistral`, etc.), flags unanchored secondary claims with `[G1_WARNING: UNANCHORED_CLAIM]`, and deterministically shuffles claim IDs (`C01..C##`) before falsification.
- **Zero Silent Truncation:** Streams responses via Server-Sent Events (`stream=True`), enforces `finish_reason == "stop"`, and automatically retries once with doubled `max_tokens` (capped at `retry_token_cap`).
- **No Literal Assistant Prefill:** Rejects trailing `role="assistant"` prefill messages at the runtime boundary.
- **100% Claim Coverage & SHA-256 Provenance (`G0`):** Verifies that `N3` evaluated every single `C##` ID in the shuffled pool and outputs a canonical SHA-256 digest of the final report.

---

## Project Layout

```text
multi-api-llm-verifier/
├── src/verifier/
│   ├── gates.py        # G1 blind shuffler, anonymizer, coverage & G0 fail-closed audit
│   └── engine.py       # AsyncOpenAI SSE router with cross-family ordering & retry logic
├── examples/
│   └── run_demo.py     # Zero-API-key offline demonstration of PASS vs DEGRADED gates
├── tests/
│   └── test_gates.py   # Deterministic pytest suite covering all invariants
├── config.example.yaml # Multi-provider routing template (Gemini / NVIDIA NIM / Mistral)
└── .env.example        # Environment variable template (never commit real keys)
```

---

## Setup & Quickstart

### 1. Install dependencies (`uv`)
```bash
uv venv
uv pip install -e ".[dev]"
```

### 2. Run the offline demo (no API keys required)
```bash
PYTHONPATH=src uv run python examples/run_demo.py
```

**Sample Output (showing `PASS` vs. fail-closed `DEGRADED`):**
```json
{
  "status": "PASS",
  "degraded_reasons": [],
  "covered_claims": ["C01", "C02", "C03", "C04"],
  "missing_claims": [],
  "report_sha256": "a1b2c3..."
}
```
When a model family collides (`N3 == N2a`) or drops claims (`C03`, `C04`), `G0` refuses to pass:
```json
{
  "status": "DEGRADED",
  "degraded_reasons": [
    "FAMILY_COLLISION(N3==N2a==google_gemini)",
    "DROPPED_CLAIMS(C03,C04)"
  ],
  "covered_claims": ["C01", "C02"],
  "missing_claims": ["C03", "C04"]
}
```

### 3. Configure live multi-API routes (optional)
```bash
cp .env.example .env
cp config.example.yaml config.yaml
# Add at least two distinct model-family API keys to .env
```

### 4. Run linter & test suite
```bash
uv run ruff check src tests examples
uv run pytest -v
```
