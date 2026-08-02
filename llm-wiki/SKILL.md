---
name: llm-wiki
description: "Maintain a persistent, LLM-built personal knowledge wiki (three layers: immutable raw/ sources, LLM-maintained pages/, and a CLAUDE.md schema), instead of re-deriving knowledge from scratch on every question like plain RAG. Trigger phrases: `ingest into wiki`, `add to wiki`, `wiki ingest`, `build a wiki`, `query the wiki`, `lint the wiki`, `wiki contradiction`, `personal knowledge base`. Pattern source: https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f"
trigger: /wiki
---

# LLM Wiki

An incrementally-compiled personal knowledge base: unlike RAG (which retrieves raw chunks fresh every query), the wiki accumulates — each ingested source updates cross-referenced, synthesized pages that stay useful without re-reading the raw material.

## Existing instance

There is already a running instance at **`/home/pakkio/wiki`** (git repo). Its `CLAUDE.md` is the authoritative, instance-specific schema — read that first for exact conventions before ingesting into it. Viewer: `cd /home/pakkio/wiki && python3 -m http.server 8000 &`, then http://localhost:8000 (Docsify-based, see Implementation notes below for why it's not a plain markdown folder).

If asked to set up a **new, separate** wiki elsewhere, scaffold the same structure (below) at the requested location — don't reuse `/home/pakkio/wiki`'s content, just its pattern.

## Three layers

1. **`raw/`** — immutable source documents. Never edit or delete. Save a verbatim copy here on every ingest, even when the source was fetched from a URL/API — don't skip this and only write synthesis; the raw-is-source-of-truth guarantee breaks otherwise (this was a real bug, caught and fixed mid-session).
2. **`pages/`** — LLM-maintained markdown: `pages/sources/` (one summary per raw source), `pages/entities/` (people, projects, tools), `pages/concepts/` (ideas/themes spanning multiple sources). Cross-reference with `[[wikilinks]]`.
3. **`CLAUDE.md`** (schema) — conventions + the ingest/query/lint workflows below, co-evolved with the user over time.

Plus `index.md` (catalog, one line per page) and `log.md` (append-only, `## [YYYY-MM-DD] <op> | <title>` entries, greppable).

## Ingest workflow

1. Read the source. If not already in `raw/`, save a verbatim copy there first.
2. **Discuss key takeaways with the user before writing anything durable** — don't file silently. Summarize what's new/notable and flag anything uncertain.
3. **Actively look for contradictions** against existing pages while reading — this is the wiki's main advantage over RAG and needs deliberate effort, not just optimism. When found: don't silently pick a number/claim. Present both sources, state which looks more authoritative and why (dated/signed papers > READMEs > work-in-progress docs; git history as tiebreaker), ask the user to confirm, then record the resolution *and the reasoning* in the source page — not just the corrected number. If a wrong claim already propagated to other pages, grep for it and fix every occurrence, don't assume it's isolated.
4. Write/update `pages/sources/<slug>.md`, then relevant `pages/entities/*.md` and `pages/concepts/*.md` (a single source can touch 10-15 pages — normal, not scope creep).
5. Update `index.md`.
6. Regenerate any nav/link manifest the viewer needs (see Implementation notes).
7. Append a `log.md` entry: what was ingested, which pages touched, any contradiction found+resolved.

## Query workflow

Read `index.md` first, drill into relevant pages (not raw sources, unless synthesis is insufficient), answer with `[[citations]]`. If the answer is itself worth keeping, offer to file it back as a new page rather than losing it to chat history.

## Lint workflow (on request)

Check for: contradictions between pages, claims superseded by newer sources, orphan pages (no inbound links), concepts mentioned repeatedly but lacking their own page, missing cross-references. Report findings; fix only unambiguous mechanical issues (dead links) automatically — confirm content-level fixes with the user.

## Implementation notes (learned building the Docsify viewer for `/home/pakkio/wiki`)

If asked to make a wiki browsable, plain markdown files in a folder aren't enough — a bare Docsify setup has real gaps that surface immediately in use:

- **Frontmatter leaks into the render.** Docsify doesn't strip YAML frontmatter by default — it shows as raw text, and worse, its auto-linkify can mangle a YAML flow-sequence like `sources: [https://example.com]` into a link that swallows the trailing `]` (404). Strip `^---\n[\s\S]*?\n---\n` from content in a `hook.beforeEach` plugin before it reaches the renderer.
- **`[[wikilinks]]` don't resolve on their own** — Docsify only understands standard `[text](path.md)` links. Maintain a generated slug→path manifest (`links.js`) and a small `beforeEach` regex pass that rewrites `[[slug]]` into a real markdown link when the slug is known, and leaves it as literal `[[text]]` when unknown (surfacing orphan/broken links instead of hiding them — matches the lint step's job).
- **No sidebar means most pages are unreachable** except via links embedded in already-loaded page bodies. Set `loadSidebar: true` and generate `_sidebar.md` alongside `links.js` — both should be derived/regenerated from what's actually on disk (a `gen-nav.sh` script), never hand-maintained, or they silently drift from the real content.
- **Non-markdown raw files (PDF, `.tex`, binaries) break under Docsify's SPA router** — it intercepts every relative link and tries to markdown-render the fetched bytes, producing garbage instead of showing the PDF. Link these with a raw `<a href="..." target="_blank">` (Docsify passes inline HTML through untouched) so the browser handles the file natively, bypassing the router entirely. Only route `.md` files through the normal `[text](path.md)` syntax.
