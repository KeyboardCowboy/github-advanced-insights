---
name: write-issue
description: Write, file, or rewrite a GitHub issue for the github-advanced-insights repo, including setting its labels and project board fields. Use this whenever the user asks to create a ticket, file an issue, log a bug, add a feature request, "add a ticket for this", or improve the wording of an existing issue — and also when a conversation surfaces something worth tracking and the user agrees to capture it. Covers the repo's issue templates, the punctuated label scheme, and the Advanced Insights Development project board.
---

# Writing issues for github-advanced-insights

An issue here is read later by someone with none of the context that produced it —
often the author, months on. The job is to leave them enough to act without
reconstructing the conversation.

**Read [`.claude/rules/issue-workflow.md`](../../rules/issue-workflow.md) first.**
It holds the types, the label scheme, the board statuses and the planning
hand-off. This file does not restate any of it — the previous version did, and
went stale the moment the templates were edited. This file covers what that one
cannot: how to make an issue *good*.

Then read the template for the type you are writing, from
`.github/ISSUE_TEMPLATE/`, and use its headings verbatim — **including the
`<!-- -->` comments, which are authoring instructions rather than decoration.**
They are invisible in the rendered issue and easy to skip, and they carry the
whole of what each field is for. Reading a template without them is not reading
the template.

## Verify before you write

The single biggest quality difference in this repo's issues is whether the claims
in them were checked. Read the code, run the query, reproduce the behaviour.

This is not ceremony. In practice it changes conclusions:

- An issue asserting a GitHub API limitation was **wrong**; one test showed the
  feature worked and the original note had compared mismatched baselines.
- A bug reported as one fault turned out to have **two independent causes**,
  found only because fixing the first one did not fix the symptom.
- #61 was filed as "the count doesn't match". The cause was a **renamed column**:
  GitHub stores status history by name and never by option id, so the rename
  orphaned half the history. Neither the reporter nor the first reading of the
  code had that; a schema introspection did.

Cite what you found as `file.py:line`. A reader who can jump straight to the code
does not have to trust your summary.

## What makes these issues good

**Lead with the story, not the mechanism.** A title naming the internal cause
tells a reader nothing about whether they care. "Shared report files have no way
to reach each other" beats "Static builds have no navigation between reports".
Open the body with the situation someone is actually in.

**Name the decision the implementer will hit.** Most issues here contain a real
fork that has to be settled before code is written — where the files travel, what
happens when two saved preferences conflict, whether a value is validated on
restore. Surfacing it turns a vague ticket into a scoped one. In an issue you are
planning rather than filing, that fork belongs under `Implementation Questions`.

**Record rejected options with the reasoning.** An alternative dismissed without
its argument gets re-proposed by the next person. Under "Alternatives considered",
say what was rejected *and why*, so the decision holds.

**Flag silent wrongness.** This tool reads a live board, so its characteristic
failure is output that looks entirely normal while resting on a wrong premise: a
truncated result set, a stale age, a filter that silently matched nothing, a
column renamed out from under its own history. That is more urgent than a visible
error, and the bug template's "How does it fail?" field exists to capture it. Say
so plainly when it applies.

**Give the reader real numbers.** "205 projects, most of them untitled" argues for
a search box. "An owner can have many projects" does not. "12 of 24 tickets
vanished" is the whole of #61.

**Fill in what only you can know.** Some fields exist for the person triaging
rather than the person reporting. The bug template's "Where it happens" is one: a
user often cannot know which stage broke, but you can, because you read the code
before writing the issue. Fill in what you actually determined and leave the rest.

## Writing an Implementation Plan

Planning is a separate job from filing, done against an issue already in the
`Planning` status. The rules file has the hand-off; what it cannot give you is
the standard.

A plan is finished when a build agent could execute it without asking anything.
That is the template's own test — "no room for interpretation or questions when
starting" — and it is stricter than it sounds. Name the files, the functions and
the shape of the change. Say what is explicitly out of scope. If a decision was
taken during planning, record what was rejected and why, because the plan is
where the next reader looks for that.

Anything you cannot settle alone goes under `Implementation Questions` as a
numbered question, with the `!` label that says what kind of answer it needs. Do
not guess and proceed; do not write a plan that hedges between two designs.

## Filing it

Create the issue with its type label:

```bash
gh issue create --repo KeyboardCowboy/github-advanced-insights \
  --title "..." --label '#Bug' --body-file <path>
```

Add a facet label too when one fits. Then set the project board fields — **a new
issue is not added to the board automatically**, so this step is not optional:

```bash
.claude/skills/write-issue/scripts/set_fields.sh <issue> <Issue Type> <Facet[,Facet]> <Status>
```

The script adds the issue to the board if it is missing, then sets all three. Its
field values are looked up on the board by name, so it needs no change when a
status is added.

| Field | Values |
|---|---|
| Issue Type | Epic, Feature Request, Task, Bug, Documentation |
| Facet | UI, Arch/DevOps, Docs (multi-select) |
| Status | see the rules file |

Priority exists as a field but is left to the user; do not guess a ranking.

## A note on `gh` writes

This machine has more than one `gh` login, and the active one is not always the
one that can write to this repository. Check before any `gh` write — creating an
issue, a label, a pull request, or setting board fields — and restore whatever
was active afterwards. See `.claude/rules/issue-workflow.md` for the board, and
the project memory for the account details.
