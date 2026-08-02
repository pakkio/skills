#!/usr/bin/env python3
"""Mini A/B: anthropic/claude-sonnet-5 baseline vs terse (verbosity-control skill).

Also probes whether OpenRouter's reasoning.effort=none is accepted/effective
for Anthropic models (it was the fix for DeepSeek via OpenRouter).
"""
import json
import os
import re
import statistics
import time
import urllib.error
import urllib.request

MODEL = "anthropic/claude-sonnet-5"
URL = "https://openrouter.ai/api/v1/chat/completions"
KEY = os.environ["OPENROUTER_API_KEY"]
N = 3  # trials per arm

IN_PRICE, OUT_PRICE = 2e-6, 10e-6  # sonnet-5 pricing ($/token)

USER_MSG = (
    "Explain the key differences between TCP and UDP, and describe the "
    "scenarios where you would choose one over the other."
)

TERSE_SYS = (
    "Be concise. Do not explain your reasoning. Do not include preambles, "
    "summaries, or commentary. Answer the question directly. If it can be "
    "answered in one sentence, answer in one sentence. Skip any text that "
    "does not directly answer the question. Maximum 150 words. No bullet "
    "points. No markdown."
)

ARMS = [
    ("A_baseline", [{"role": "user", "content": USER_MSG}], {},
     "A baseline (defaults)"),
    ("B_terse", [
        {"role": "system", "content": TERSE_SYS},
        {"role": "user", "content": USER_MSG}],
     {"max_tokens": 400, "reasoning": {"effort": "none", "enabled": False}},
     "B terse + reasoning off"),
]


def call(body, timeout=120):
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        URL, data=data,
        headers={"Authorization": f"Bearer {KEY}",
                 "Content-Type": "application/json"})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode()), time.monotonic() - t0
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:400]}")


def run_trial(label, messages, extra):
    variants = [
        dict(extra),
        {k: v for k, v in extra.items() if k != "reasoning"},  # drop reasoning if rejected
        {"max_tokens": extra.get("max_tokens")} if "max_tokens" in extra else {},
    ]
    used, last_err = None, None
    for body_extra in variants:
        body = {"model": MODEL, "messages": messages, **body_extra}
        try:
            payload, lat = call(body)
            used = body_extra
            break
        except RuntimeError as e:
            last_err = e
    if used is None:
        raise RuntimeError(f"{label}: all variants failed: {last_err}")

    content = payload["choices"][0]["message"]["content"] or ""
    usage = payload.get("usage", {})
    comp_tok = usage.get("completion_tokens", 0)
    rt = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
    prompt_tok = usage.get("prompt_tokens", 0)
    cost = prompt_tok * IN_PRICE + comp_tok * OUT_PRICE
    words = len(re.findall(r"\S+", content))
    bullets = len(re.findall(r"^\s*[-*•]|\d+\.\s", content, re.M))
    return {"arm": label, "content": content, "completion_tokens": comp_tok,
            "reasoning_tokens": rt, "prompt_tokens": prompt_tok,
            "latency_s": round(lat, 2), "cost_usd": cost, "words": words,
            "bullets": bullets, "params_used": used}


def main():
    results = {l: [] for l, _, _, _ in ARMS}
    for i in range(N):
        for label, msgs, extra, _ in ARMS:
            try:
                r = run_trial(label, msgs, extra)
            except Exception as e:
                print(f"[trial {i+1}] {label} FAILED: {e}")
                continue
            results[label].append(r)
            print(f"[trial {i+1}] {label}: ct={r['completion_tokens']} "
                  f"(reasoning {r['reasoning_tokens']}), {r['words']}w, "
                  f"{r['latency_s']}s, ${r['cost_usd']*1e6:.1f}u, "
                  f"params={sorted(r['params_used'])}")

    print("\n=== SUMMARY (median / mean) ===")
    metrics = ["completion_tokens", "reasoning_tokens", "words", "bullets",
               "latency_s", "cost_usd"]
    names = {l: n for l, _, _, n in ARMS}
    print(f"{'metric':<18}" + "".join(f"{names[l]:<24}" for l, _, _, _ in ARMS))
    for m in metrics:
        row = f"{m:<18}"
        for label, _, _, _ in ARMS:
            vals = [r[m] for r in results[label]]
            mult = 1e6 if m == "cost_usd" else 1
            row += f"{statistics.median(vals)*mult:.1f} (mean {statistics.mean(vals)*mult:.1f})".ljust(24)
        print(row)

    for label, _, _, name in ARMS:
        with open(f"ab_sonnet5_{label}.txt", "w", encoding="utf-8") as f:
            for i, r in enumerate(results[label]):
                f.write(f"===== {label} trial {i+1} ({r['words']} words, "
                        f"ct={r['completion_tokens']} rt={r['reasoning_tokens']}) "
                        f"=====\n{r['content']}\n\n")
    print("\nOutputs saved to ab_sonnet5_A_baseline.txt and ab_sonnet5_B_terse.txt")


if __name__ == "__main__":
    main()
