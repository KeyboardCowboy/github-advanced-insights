# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
python3 ticket_aging_server.py              # the app, at http://localhost:8080
python3 ticket_aging_server.py --port 8080  # $PORT, then 8080, is the default

python3 ticket_aging.py refresh <slug>      # fetch + normalize + build
python3 ticket_aging.py normalize <slug>    # no network; reads the raw cache
python3 ticket_aging.py report <slug>       # terminal table, no API calls
python3 ticket_aging.py list                # what is defined
```

Tests:

```bash
python3 -m unittest discover                # everything; stdlib only
python3 -m unittest tests.test_bins          # one module
python3 -m unittest tests.browser.test_report_page.ScopeFilters              # one class
python3 -m unittest tests.browser.test_report_page.ScopeFilters.test_x       # one test

pip install -r requirements-dev.txt && playwright install chromium   # once
python3 -m unittest discover -s tests/browser -t .                   # browser only
```

There is no build step, no linter, and no dependency file for the tool itself.
`requirements-dev.txt` exists solely for Playwright. Without it the browser
tests **skip**, and `python3 -m unittest discover` still passes on a plain
checkout — that property is deliberate and CI runs the two as separate jobs to
keep proving it. Python **3.9** is the supported floor and is a CI matrix leg,
so no newer syntax.

`tests/README.md` is the authoritative guide to the suite — fixtures, goldens,
and the browser-test traps. Read it before writing tests.

## Architecture

### Three stages, deliberately separate

`ticket_aging.py` is the pipeline and the CLI:

| Stage | Reads | Writes |
|---|---|---|
| `fetch` | GitHub | `cache/<slug>-raw.json` |
| `normalize` | raw JSON + definition + project | `cache/<slug>-view-model.json` |
| `build` | template + view model | `cache/<slug>.html` |

**Every derived value is computed in `normalize`** — stats, histogram bins,
batch flags, bar widths, note prose. The template does geometry and nothing
else. Changing how a number is calculated should never mean touching a view.

`normalize` is a pure function of its three input files: ages are measured from
the raw file's `fetched_at`, never from `now()`. That determinism is what makes
the golden-file tests possible, so do not reintroduce a clock into it.

### Code vs. workspace

`workspace.py` resolves where this installation's data lives — `accounts.json`,
`projects.json`, `definitions/`, `cache/` — honouring `$GH_INSIGHTS_HOME`.
`workspace/` is gitignored, so an upstream pull never conflicts with local
configuration and a contribution never carries someone's board identifiers.

Ownership chain: a **report definition** names a **project** by id; a project
names a **board** (owner + number) and an **account** by id; an account names a
*source* for a token (the `gh` CLI or an env var), never a token. That last part
matters because a workspace can be shared as its own repo.

### Status history is recorded by name, not by id

GitHub writes a column's *name of the day* into every status-change event and exposes no
option id anywhere in the timeline, so a renamed column orphans its own history and the
reports measuring it silently shrink (#61). `status_ledger.py` is the tool's own record:
every fetch notes the board's `[{id, name}]`, and `fetch` freezes the resulting alias set
into the raw cache as `measure_status_names` so `normalize` stays a function of its inputs.
A former name now used by a *different* column is dropped rather than trusted.

Raw caches written before this exist in the wild and have no `measure_status_names`;
normalize falls back to the column's current name, which is what they were built with.

### One network seam

Every GraphQL call in the tool goes through `github.graphql`. Nothing else opens
a socket. This is what makes the browser tests affordable: `fake_github.install()`
replaces that one name and the whole tool goes offline — no mock HTTP server, no
request interception.

### The template runs in two contexts

`views/ticket-aging.html` probes `/api/reports` at load. If the local server
answers, it runs as an app with a sidebar, refresh controls and a dashboard; if
nothing answers, it falls back to the view model baked into its `#view-model`
data island and hides the sidebar. That second path is what makes a built
`cache/<slug>.html` shareable as a standalone file. The page also renders
correctly against an *empty* model, showing zeros.

The build stage rewrites **only** the data island, matched by id. Everything
else in that file is fixed source.

### The server is a thin JSON API

`ticket_aging_server.py` serves the three views from `views/` (read per request,
so edits show on a plain reload) plus a small JSON API. It binds `127.0.0.1`
only — refreshing spends real credentials. Refreshes are serialized by a single
module-level `REFRESH_LOCK`, which is why client-side sweeps run sequentially
rather than in parallel.

The three views are self-contained HTML with inline CSS and JS — no bundler, no
shared asset. Each defines its own theme tokens on `:root` with dark scopes for
both `prefers-color-scheme` and an explicit `data-theme`.

## Traps that have cost real time

- **`workspace.py` snapshots its paths at import time.** `tests/helpers.py` sets
  `$GH_INSIGHTS_HOME` at module level and must be imported *before* anything from
  the tool. A test module that imports a tool module — even transitively, e.g. a
  helper that does `from github import ...` at file scope — points the whole
  process at the developer's real workspace and fails unrelated tests.
- **`fake_github.install()` must run before the tool is imported.** Every module
  does `from github import graphql`, copying the reference; patching afterwards
  rebinds a name nobody reads. `tests/browser/serve_stub.py` exists to enforce
  that ordering.
- **`fake_github.graphql` matches on query substrings, in order.** Several
  queries share a shape; the discriminator is usually a field only one caller
  asks for. It raises on an unrecognised query rather than returning `{}`, so
  teach it about a new call instead of letting a test reach the network.
- **One workspace per test class**, shared across its methods, which unittest
  runs alphabetically. Assert against the list as it stands rather than fixed
  slugs, or give a destructive test its own class.
- **Stale `tests/fixtures/workspace/cache/*-view-model.json`** — gitignored build
  output that CI never has. If tests fail locally but not in CI (typically ones
  asserting a report was "never fetched"), delete those files first.
- **`expect(locator)` over reading state after an action.** `aria-current` flips
  when the sidebar redraws, which is before the view model arrives.

## Conventions

- **Comments explain *why*, at length, in prose.** This codebase deliberately
  documents the reasoning and the rejected alternative next to the code, often
  citing the issue number that motivated it. Match that density; a terse patch
  reads as foreign here.
- **Commits** are imperative subject, wrapped body explaining the problem and
  the reasoning, ending `Refs #NN`. Work lands on a branch (`feat/`, `chore/`,
  `fix/`) and merges via PR.
- **Issues** follow `.claude/rules/issue-workflow.md`: five templates in
  `.github/ISSUE_TEMPLATE/`, a punctuated label scheme (`#` type, `!` blocked
  on a human, unpunctuated facet), and a board where Bug/Feature/Task pass
  through `Planning` — an agent drafts the Implementation Plan, and nothing
  reaches `Ready` without an explicit human approval. The `write-issue` skill
  covers how to write one well; use it rather than filing by hand.
- **This is a public repository.** Keep real org, board, account and issue
  identifiers out of source, docs and fixtures; the vocabulary to use is the
  fixtures' own (`acme`, board 1, issues 101/102).
