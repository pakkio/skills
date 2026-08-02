---
name: verbosity-control
description: "Cut output tokens and cost from reasoning models (DeepSeek V4 Flash, OpenAI o-series/GPT-5.x, Gemini thinking) via explicit output contracts, hard token budgets, format constraints, and API-level reasoning-effort control. Trigger phrases: `limit verbosity`, `make it terse`, `reduce tokens`, `concise prompts`, `cut output cost`, `stop over-explaining`."
trigger: /terse
---

# /terse — Verbosity Control

Stop reasoning models from over-explaining. Reasoning models respond to **explicit output contracts**, not polite requests. Apply these levers in order of impact.

## 1. Core three-instruction directive (works for most cases)

Append to system prompt or top of user message:

```
Be concise. Do not explain your reasoning. Do not include
preambles, summaries, or "here's how I did it" commentary.
Answer the question directly. If it can be answered in one
sentence, answer in one sentence. Skip any text that does
not directly answer the question.
```

## 2. Hard output budget (most reliable lever)

Explicit budgets beat adjectives like "concise" — the model tokenizes its own limit and stops.

```
Limit your answer to N words.
```

Stricter variant:

```
Maximum 150 words. No bullet points. No code blocks unless asked for.
```

## 3. Coding: constrain the format, not the tone

```
Return ONLY the code. No explanation, no surrounding text,
no markdown fences, no comments in the code unless the original
had them.
```

Diffs/patches:

```
Output a git diff only. Do not describe the change.
```

## 4. Kill the thinking tax at the API level (bigger win than prompting)

Prompts alone don't stop internal reasoning tokens — the real 2-3x cost driver. Set API params:

```python
client.chat.completions.create(
    model="deepseek-v4-flash",
    messages=messages,
    reasoning_effort="low",          # none / low / high / max
    extra_body={"thinking": {"type": "disabled"}}  # or "enabled"
)

# OpenRouter (verified on deepseek/deepseek-v4-flash-0731):
# `thinking.type=disabled` is silently IGNORED here — use this instead:
client.chat.completions.create(
    model="deepseek/deepseek-v4-flash-0731",
    messages=messages,
    reasoning={"effort": "none", "enabled": False}  # 0 reasoning tokens
)
```

Rule of thumb: `disabled`/`low` for extraction, classification, chat, simple edits → **50-80% fewer output tokens**. `max` only for hard agentic/coding problems where the quality delta pays for itself.

## 5. Structured output = verbosity shield

```
Respond with JSON only, schema: {"answer": string, "confidence": number}.
No markdown, no code fences, no extra keys.
```

## 6. Agent loops: stop feedback inflation

The most expensive verbosity feeds back into the next turn's context. Append to system prompt in multi-turn agents:

```
Every previous assistant message is an internal tool transcript.
Never restate it. Never repeat information already in the conversation.
```

## Anti-patterns that don't work

- ❌ "Please be as concise as possible" — too soft, gets ignored
- ❌ "Don't be verbose" alone — vague, default behavior persists
- ❌ Threats/pleading ("You MUST NOT...") — weak effect on reasoning models
- ❌ Only setting `max_tokens` — truncates mid-thought, produces garbage instead of brevity (a sane cap still forces economy)

## Provider notes

- **DeepSeek (v4-flash)**: thinking tokens billed as OUTPUT tokens ($0.28/1M). Disable thinking or set `reasoning_effort=low` for simple tasks. ⚠️ **OpenRouter ignores `thinking.type=disabled`** (silently still bills reasoning tokens; A/B-verified on `deepseek/deepseek-v4-flash-0731`: 269->0 reasoning tokens). Use `reasoning: {"effort": "none", "enabled": false}` there; `thinking.type=disabled` remains correct on DeepSeek's native API.
- **OpenAI o-series / GPT-5.x**: `reasoning_effort` parameter; thinking tokens billed as output.
- **Gemini (thinking)**: thinking-budget / temperature controls.
- **Anthropic Claude**: `max_tokens` cap + style directives are most effective.
