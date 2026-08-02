#!/usr/bin/env python3
"""A/B test: deepseek/deepseek-v4-flash-0731 baseline vs terse (verbosity-control skill).

Arm A: model defaults.
Arm B: terse skill as documented (terse directive + 150-word budget +
       thinking.disabled + reasoning_effort low)  -> thinking lever is inert on OR.
Arm C: terse with the working OpenRouter knob (reasoning.effort=none) +
       terse directive + 150-word budget.
Interleaves trials to balance provider load.
"""
import json
import os
import re
import statistics
import time
import urllib.error
import urllib.request

MODEL = "deepseek/deepseek-v4-flash-0731"
URL = "https://openrouter.ai/api/v1/chat/completions"
KEY = os.environ["OPENROUTER_API_KEY"]
N = 5  # trials per arm

IN_PRICE, OUT_PRICE = 0.09e-6, 0.18e-6  # v4-flash-0731 pricing ($/token)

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
    ("A_baseline",
     [{"role": "user", "content": USER_MSG}],
     {},
     "A baseline (defaults)"),
    ("B_terse_doc",
     [{"role": "system", "content": TERSE_SYS},
      {"role": "user", "content": USER_MSG}],
     {"max_tokens": 400, "reasoning_effort": "low", "thinking": {"type": "disabled"}},
     "B skill as-documented"),
    ("C_terse_fixed",
     [{"role": "system", "content": TERSE_SYS},
      {"role": "user", "content": USER_MSG}],
     {"max_tokens": 400, "reasoning": {"effort": "none", "enabled": False}},
     "C terse + reasoning off"),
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
            payload = json.loads(resp.read().decode())
        return payload, time.monotonic() - t0
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:400]}")


def run_trial(label, messages, extra):
    # fall back to fewer params if OpenRouter rejects any
    variants = [
        dict(extra),
        {k: v for k, v in extra.items() if k != "reasoning"},
        {k: v for k, v in extra.items() if k != "thinking"},
        {k: v for k, v in extra.items()
         if k not in ("reasoning", "thinking", "reasoning_effort")},
    ]
    used = None
    last_err = None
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
    content_tok = max(comp_tok - rt, 0)
    prompt_tok = usage.get("prompt_tokens", 0)
    cost = prompt_tok * IN_PRICE + comp_tok * OUT_PRICE
    words = len(re.findall(r"\S+", content))
    sentences = len(re.findall(r"[.!?]+(?:\s|$)", content)) or 1
    bullets = len(re.findall(r"^\s*[-*•]|\d+\.\s", content, re.M))
    return {
        "arm": label, "content": content,
        "completion_tokens": comp_tok, "reasoning_tokens": rt,
        "content_tokens": content_tok, "prompt_tokens": prompt_tok,
        "latency_s": round(lat, 2), "cost_usd": cost,
        "words": words, "sentences": sentences, "bullets": bullets,
        "params_used": used,
    }


def med(vals):
    return statistics.median(vals)


def fmt(vals, mult=1):
    return f"{med(vals) * mult:.1f} (mean {statistics.mean(vals) * mult:.1f})"


def main():
    results = {label: [] for label, _, _, _ in ARMS}
    for i in range(N):
        for label, msgs, extra, _ in ARMS:
            try:
                r = run_trial(label, msgs, extra)
            except Exception as e:
                print(f"[trial {i+1}] {label} FAILED: {e}")
                continue
            results[label].append(r)
            print(f"[trial {i+1}] {label}: ct={r['completion_tokens']} "
                  f"(reasoning {r['reasoning_tokens']}, content {r['content_tokens']}), "
                  f"{r['words']}w, {r['latency_s']}s, "
                  f"${r['cost_usd']*1e6:.2f}u")

    print("\n=== SUMMARY (median / mean) ===")
    names = {label: name for label, _, _, name in ARMS}
    metrics = ["completion_tokens", "reasoning_tokens", "content_tokens",
               "words", "sentences", "bullets", "latency_s", "cost_usd"]
    print(f"{'metric':<18}" + "".join(f"{names[l]:<26}" for l, _, _, _ in ARMS))
    for m in metrics:
        mult = 1e6 if m == "cost_usd" else 1
        row = f"{m:<18}"
        for label, _, _, _ in ARMS:
            row += f"{fmt([r[m] for r in results[label]], mult):<26}"
        print(row)

    print("\n=== REDUCTION vs A (median %) ===")
    for label, _, _, name in ARMS[1:]:
        print(f"{name}:")
        for m in ["completion_tokens", "reasoning_tokens", "words",
                  "latency_s", "cost_usd"]:
            a = med([r[m] for r in results["A_baseline"]])
            b = med([r[m] for r in results[label]])
            if a:
                print(f"  {m:<18} {a:8.1f} -> {b:8.1f}  ({100*(1-b/a):5.1f}% cut)")

    for label, _, _, name in ARMS:
        with open(f"ab_{label}.txt", "w", encoding="utf-8") as f:
            for i, r in enumerate(results[label]):
                f.write(f"===== {label} trial {i+1} ({r['words']} words, "
                        f"ct={r['completion_tokens']} rt={r['reasoning_tokens']}) "
                        f"=====\n{r['content']}\n\n")
    print("\nOutputs saved to ab_A_baseline.txt, ab_B_terse_doc.txt, ab_C_terse_fixed.txt")


if __name__ == "__main__":
    main()
