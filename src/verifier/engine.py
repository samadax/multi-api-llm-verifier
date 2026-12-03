"""Async SSE-streaming, cross-family router for OpenAI-compatible LLM endpoints."""

from __future__ import annotations

import os
import time
from typing import Any

from openai import AsyncOpenAI

from .gates import assert_no_literal_prefill


def estimate_tokens(messages: list[dict[str, str]]) -> int:
    return max(1, sum(len(m.get("content", "")) for m in messages) // 4)


def resolve_armed_routes(node_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in node_cfg.get("routes", []) if os.environ.get(r["env_key"], "").strip()]


async def invoke_peer_node(
    node_id: str,
    node_cfg: dict[str, Any],
    messages: list[dict[str, str]],
    exclude_families: set[str] | None = None,
    max_length_retries: int = 1,
    retry_token_cap: int = 16000,
) -> dict[str, Any]:
    """
    Invoke an OpenAI-compatible LLM endpoint over SSE with context-budget preflight,
    cross-family preference ordering, and automatic retry on finish_reason == 'length'.
    """
    assert_no_literal_prefill(messages)
    t0 = time.perf_counter()
    armed = resolve_armed_routes(node_cfg)
    if not armed:
        return {
            "node": node_id,
            "status": "UNCONFIGURED",
            "family": None,
            "model": None,
            "finish_reason": None,
            "content": "",
            "elapsed_s": 0.0,
        }

    est_tokens = estimate_tokens(messages)
    excl = exclude_families or set()
    ordered = [r for r in armed if r.get("family") not in excl] + [r for r in armed if r.get("family") in excl]

    for route in ordered:
        max_ctx = int(route.get("max_input_tokens", 120000))
        if est_tokens > int(max_ctx * 0.90):
            continue

        api_key = os.environ[route["env_key"]].strip()
        timeout_s = float(route.get("timeout_seconds", 120))
        client = AsyncOpenAI(api_key=api_key, base_url=route["base_url"], timeout=timeout_s, max_retries=0)
        cur_max_tok = int(route.get("max_tokens", 6000))

        for attempt in range(max_length_retries + 1):
            parts: list[str] = []
            finish_reason: str | None = None
            stream = await client.chat.completions.create(
                model=route["model"],
                messages=messages,
                max_tokens=cur_max_tok,
                temperature=float(route.get("temperature", 0.15)),
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices:
                    ch = chunk.choices[0]
                    if getattr(ch.delta, "content", None):
                        parts.append(ch.delta.content)
                    if ch.finish_reason:
                        finish_reason = ch.finish_reason

            content = "".join(parts).strip()
            if finish_reason == "length" and attempt < max_length_retries and cur_max_tok < retry_token_cap:
                cur_max_tok = min(cur_max_tok * 2, retry_token_cap)
                continue

            if content:
                return {
                    "node": node_id,
                    "status": "OK" if finish_reason == "stop" else f"TRUNCATED:{finish_reason}",
                    "family": route.get("family", route["provider"]),
                    "model": route["model"],
                    "finish_reason": finish_reason,
                    "content": content,
                    "elapsed_s": round(time.perf_counter() - t0, 2),
                }

    return {
        "node": node_id,
        "status": "ERROR",
        "family": None,
        "model": None,
        "finish_reason": None,
        "content": "",
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
