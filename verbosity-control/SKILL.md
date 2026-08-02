---
name: verbosity-control
description: "Cut token cost two ways: (1) output-side — stop reasoning models from over-explaining via explicit output contracts, hard token budgets, format constraints, and API-level reasoning-effort control; (2) tool-side — route research/search/secret-handling through local MCP servers (context-mode, crawler-search, dotenv) instead of raw Bash/Read/WebFetch so bulk data stays out of the conversation. Trigger phrases: `limit verbosity`, `make it terse`, `reduce tokens`, `concise prompts`, `cut output cost`, `stop over-explaining`, `spare tokens`, `save context`, `use local MCP`, `don't dump raw output`."
trigger: /terse
---

# /terse — Verbosity Control

Stop reasoning models from over-explaining, and stop tool calls from dumping raw bulk data into context. Two independent levers — apply both when relevant.

## Part A: Output-side (model over-explaining)

Reasoning models respond to **explicit output contracts**, not polite requests. Apply these levers in order of impact.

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

## Part B: Tool-side (raw bulk data flooding context)

This machine has local MCP servers that keep bulk data out of the conversation. Prefer them over the raw tool whenever the task is "search/analyze/process," not "observe a short fixed result" or "mutate state."

### Decision table

| Task | Don't | Do |
|---|---|---|
| Read a big file to summarize/grep/extract from it | `Read` (loads full bytes into context) | `mcp__plugin_context-mode_context-mode__ctx_execute_file` — analysis code runs in a sandbox, only `console.log()` output enters context |
| Run a shell command whose output you'll filter/count/aggregate | `Bash` | `mcp__plugin_context-mode_context-mode__ctx_batch_execute` (parallel commands, auto-indexed, optional `queries` for inline matches) or `ctx_execute(language:"shell", ...)` |
| Ask several related questions about anything already indexed | Re-reading files/re-running commands | `mcp__plugin_context-mode_context-mode__ctx_search(queries:[...])` — batch all questions in one call |
| Fetch a web page/doc to reference later | `WebFetch` inline | `mcp__plugin_context-mode_context-mode__ctx_fetch_and_index` then `ctx_search` |
| Need full-text/regex search over a set of crawled URLs | Fetching pages one by one | `mcp__crawler-search__crawl_url` to index, then `mcp__crawler-search__search_text` / `search_regex` — only matching snippets return, not full pages |
| Check/mask/scan for secrets in env files | `cat .env` / `Read` on env files | `mcp__dotenv__get_env_masked`, `mcp__dotenv__scan_file`, `mcp__dotenv__describe_env_value` — values never land in plaintext in context |

### Rules that keep this from backfiring

1. **Read stays correct if you're about to Edit.** Edit needs exact bytes to match against — don't route edit-bound reads through ctx_execute_file.
2. **Bash stays correct for short fixed output or state mutation** (`git status` on a clean tree, `mkdir`, `git commit`, navigation). Only reroute when you intend to *process* the output.
3. **File writes always go through native Write/Edit.** `ctx_execute*` sandboxes discard their filesystem — nothing written there persists to disk.
4. **Batch, don't trickle.** One `ctx_batch_execute` with N commands beats N separate Bash calls; one `ctx_search` with an array of queries beats N separate searches.
5. **Check before recommending from memory/index.** A cached search hit describes state *when it was indexed* — verify a file/symbol still exists before acting on it if the finding is more than trivially stale.

### Quick recipes

**Summarize a large log file:**
```
ctx_execute_file(path="build.log", language="javascript", code="
  const lines = require('fs').readFileSync('build.log','utf8').split('\\n');
  const errors = lines.filter(l => /error/i.test(l));
  console.log(errors.slice(0,20).join('\\n'));
")
```

**Parallel repo survey instead of 5 sequential Bash calls:**
```
ctx_batch_execute(commands=[
  {label:"git log", command:"git log --oneline -20"},
  {label:"deps", command:"cat package.json"},
  {label:"test files", command:"find . -name '*.test.js'"}
], queries=["which files changed most recently", "is jest or vitest used"])
```

**Crawl + search instead of fetching every page:**
```
crawl_url(url="https://docs.example.com")
search_text(query="rate limit")
```
