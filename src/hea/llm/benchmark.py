"""Small repeatable benchmark for a locally running llama.cpp server."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path

from hea.core.config import load_config
from .backend import LlamaCppBackend, LlamaCppConfig
from .types import ChatMessage, GenerationRequest


async def _run(config_path: Path, runs: int, prompt: str) -> dict:
    settings = load_config(config_path).llm
    backend = LlamaCppBackend(LlamaCppConfig(
        base_url=settings.base_url,
        model=settings.model,
        timeout_seconds=settings.timeout_seconds,
        max_response_bytes=settings.max_response_bytes,
    ))
    if not await backend.health():
        raise RuntimeError("llama.cpp server is not ready; start it and wait for /health status=ok")
    latencies = []
    completion_rates = []
    token_counts = []
    for _ in range(runs):
        request = GenerationRequest(messages=(ChatMessage("user", prompt),), model=settings.model, max_tokens=128, temperature=0.0)
        started = time.perf_counter()
        result = await backend.generate(request)
        elapsed = time.perf_counter() - started
        latencies.append(elapsed)
        if result.usage.completion_tokens is not None and elapsed > 0:
            token_counts.append(result.usage.completion_tokens)
            completion_rates.append(result.usage.completion_tokens / elapsed)
    report = {
        "backend": "llama.cpp-local",
        "runs": runs,
        "model_alias": settings.model,
        "latency_seconds": {
            "min": round(min(latencies), 4),
            "median": round(statistics.median(latencies), 4),
            "mean": round(statistics.mean(latencies), 4),
            "max": round(max(latencies), 4),
        },
        "completion_tokens_reported": token_counts,
        "completion_tokens_per_second_observed": [round(item, 3) for item in completion_rates],
        "note": "Measured against the local server. Token rates are reported only when the server supplies completion_tokens; this is not a model-quality benchmark.",
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark the configured local llama.cpp backend")
    parser.add_argument("--config", type=Path, default=Path("config/hea.toml"))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--prompt", default="Reply with a short greeting in Spanish.")
    args = parser.parse_args()
    if not 1 <= args.runs <= 20:
        parser.error("--runs must be between 1 and 20")
    try:
        report = asyncio.run(_run(args.config, args.runs, args.prompt))
    except Exception as exc:
        parser.exit(2, f"Benchmark failed: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
