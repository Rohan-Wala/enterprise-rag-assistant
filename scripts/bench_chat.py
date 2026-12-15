#!/usr/bin/env python3
"""Measure first-token time and generation speed through the AI service.

Standard library only, so it runs on the host without installing anything.
Usage: make bench            (or: make bench ARGS="--runs 5 --max-tokens 300")
"""

import argparse
import json
import statistics
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PROMPTS = [
    "Explain what a vector database is in two sentences.",
    "List three risks of storing company documents in a shared search index.",
    "Summarize how retrieval-augmented generation works in one short paragraph.",
]


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = ROOT / ".env"
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
    return env


def run_once(url: str, token: str, prompt: str, max_tokens: int) -> dict:
    body = json.dumps(
        {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens}
    ).encode()
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    stats = None
    with urllib.request.urlopen(request, timeout=600) as response:
        for raw in response:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            event = json.loads(line[len("data:"):].strip())
            if event["type"] == "error":
                raise RuntimeError(event["message"])
            if event["type"] == "done":
                stats = event["stats"]
    if stats is None:
        raise RuntimeError("The stream ended without a final 'done' event.")
    return stats


def seconds(ms) -> str:
    return "n/a" if ms is None else f"{ms / 1000:.1f} s"


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def main() -> int:
    env = load_env()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=3, help="measured runs after one warm-up (default 3)")
    parser.add_argument("--max-tokens", type=int, default=200, help="reply length cap per run (default 200)")
    parser.add_argument("--url", default=f"http://localhost:{env.get('AI_PORT', '8000')}/v1/chat")
    args = parser.parse_args()

    token = env.get("AI_SERVICE_TOKEN", "")
    if not token:
        print("AI_SERVICE_TOKEN not found in .env. Run `make init` first.", file=sys.stderr)
        return 1

    model = env.get("OLLAMA_MODEL", "llama3.2:1b")
    num_ctx = env.get("OLLAMA_NUM_CTX", "2048")
    print(f"Model {model}, context {num_ctx}, up to {args.max_tokens} tokens per reply\n")

    try:
        print("Warm-up run (loads the model, not counted)...")
        warm = run_once(args.url, token, PROMPTS[0], args.max_tokens)
        print(f"  model load {seconds(warm.get('load_ms'))}, first token {seconds(warm.get('ttft_ms'))}\n")

        print(f"{'run':>4}  {'first token':>11}  {'tokens/s':>8}  {'reply tokens':>12}")
        results = []
        for i in range(args.runs):
            stats = run_once(args.url, token, PROMPTS[i % len(PROMPTS)], args.max_tokens)
            results.append(stats)
            tps = stats.get("tokens_per_second")
            print(
                f"{i + 1:>4}  {seconds(stats.get('ttft_ms')):>11}  "
                f"{(f'{tps:.1f}' if tps else 'n/a'):>8}  {stats.get('completion_tokens') or 'n/a':>12}"
            )
    except urllib.error.HTTPError as exc:
        print(f"\nThe AI service answered HTTP {exc.code}. 401 means the token in .env is wrong.", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"\nCannot reach {args.url} ({exc.reason}). Is the stack running? Try: make up", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"\nThe model reported: {exc}", file=sys.stderr)
        return 1

    ttft = median([r.get("ttft_ms") for r in results])
    tps = median([r.get("tokens_per_second") for r in results])
    print(f"\nMedian first token {seconds(ttft)}, median speed {tps if tps is not None else 'n/a'} tokens/s")
    print("\nPaste into docs/hardware.md (get peak RAM from `docker stats --no-stream` while a reply is running):")
    print(
        f"| {date.today().isoformat()} | {model} | {num_ctx} | {seconds(ttft)} | "
        f"{tps if tps is not None else 'n/a'} | |"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
