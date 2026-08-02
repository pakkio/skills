# skills

Agent skills for Claude Code / Freebuff-style agents.

## verbosity-control (trigger: `/terse`)

Stops reasoning models from over-explaining. Applies **explicit output contracts** — not polite requests — in order of impact:

1. Core three-instruction terse directive
2. Hard word budget (`Maximum N words`)
3. Format constraints (code-only / diff-only)
4. API-level thinking control (per provider — see below)
5. Structured output (JSON-only)
6. Agent-loop feedback rules

### Verified on (A/B tested via OpenRouter, 5 trials/arm)

| metric | deepseek-v4-flash-0731 | claude-sonnet-5 |
|---|---|---|
| output tokens | 1846 → **88** (−95%) | 1142 → **215** (−81%) |
| cost | −93% | −79% |
| latency | 41s → **1.4s** | 12.8s → **4.0s** |
| quality | intact | intact |

### Provider notes (measured)

- **DeepSeek (via OpenRouter)**: `thinking: {type: disabled}` is **silently ignored** — reasoning tokens still billed as output. Use `reasoning: {effort: "none", enabled: false}` → 0 reasoning tokens.
- **DeepSeek (native API)**: `thinking: {type: disabled}` works.
- **Claude Sonnet 5 (via OpenRouter)**: 0 reasoning tokens by default — the thinking lever is a no-op. `max_tokens` cap + style directives carry all the savings.
- **OpenAI o-series / GPT-5.x**: `reasoning_effort`; thinking billed as output.

### Install

```bash
cp -r verbosity-control ~/.claude/skills/
```

### Reproduce the A/B test

```bash
OPENROUTER_API_KEY=sk-or-... python benchmarks/ab_terse_test.py   # deepseek v4-flash-0731
OPENROUTER_API_KEY=sk-or-... python benchmarks/ab_sonnet5.py       # claude-sonnet-5
```
