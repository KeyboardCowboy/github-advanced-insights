# Issue workflow

The types, labels, board statuses and hand-offs that issues in this repository
move through. This file is the single source of truth for that vocabulary;
`.claude/skills/write-issue/SKILL.md` covers how to *write* a good issue and
points here for the process.

Kept separate on purpose. The skill used to restate the templates, and drifted
the moment they were edited — it still claimed there was no Epic template long
after one existed. Anything that restates what a template or a label already
says belongs in neither file: read the source.

## Issue types

Five templates in `.github/ISSUE_TEMPLATE/`, each applying its own type label.
Blank issues are disabled; Task is the deliberate catch-all.

| Template | Type | Label | Planning? |
|---|---|---|---|
| `1-bug.md` | Bug | `#Bug` | yes |
| `2-feature.md` | Feature request | `#Feature` | yes |
| `3-task.md` | Task | `#Task` | yes |
| `4-documentation.md` | Documentation | `#Documentation` | no |
| `5-epic.md` | Epic | `#Epic` | no |

**Read the template file for the type you are writing, every time, and use its
headings verbatim.** Do not work from memory or from a copy embedded elsewhere.
The templates get edited; an issue written against a stale idea of them creates
exactly the inconsistency they exist to prevent.

**The `<!-- -->` comments are instructions, and they are the most important part
of the file.** They were written deliberately, one per section, and they say what
the field is for, what a good answer contains, and which of a checkbox list to
tick. They are invisible in the rendered issue, which makes them easy to skip —
and an agent that strips comments before reading has discarded the only guidance
the template carries. Read every one and do what it says. Whether you leave them
in the body you file does not matter; whether your content answers them does.

Where a template offers a checkbox list, tick one of its options rather than
writing your own wording — those vocabularies stay scannable only if everyone
uses them. Where a template has a section, keep the section even if the answer
is short. If genuinely important material has no home, add a `Notes` section at
the end rather than distorting a field to hold it.

An **Epic** is a container. Its children are linked as GitHub sub-issues, which
the issue itself displays and tracks, so an epic needs no table of children and
no dependency list written by hand. Scope and Acceptance Criteria are its whole
job: an epic without a boundary becomes an endless bucket.

## Labels

Punctuation carries meaning, so the prefix tells you what kind of label it is at
a glance.

| Prefix | Meaning | Values |
|---|---|---|
| `#` | What the issue **is**. Exactly one, applied by the template. | `#Bug` `#Feature` `#Task` `#Documentation` `#Epic` |
| `!` | What the issue **is waiting on**. Blocks progress. | `!Needs Approval` `!Needs Decision` `!Needs Design` `!Needs Research` |
| *(none)* | Facet — which part of the system. Optional, more than one allowed. | `UI/UX` `Architecture/DevOps` |

The `!` labels are how the board says whose turn it is. An issue carrying one is
waiting on a human; an issue without one is either being worked or is idle.

| Label | Means |
|---|---|
| `!Needs Approval` | A drafted implementation plan is waiting on sign-off. The agent is finished and waiting. |
| `!Needs Decision` | Blocked on a call a human has to make. The agent is stuck. |
| `!Needs Design` | A UI or UX decision is required first. |
| `!Needs Research` | Unknowns to resolve before this can be scoped. |

The difference between the first and the rest matters when triaging: approval is
a read-and-nod, the others need actual thought.

## Board statuses

The project board is **Advanced Insights Development** (KeyboardCowboy project
1), which is also the board this tool's own reports read — so a status added
here becomes a column the reports measure.

| Status | Means |
|---|---|
| `Backlog` | Filed. Nobody has looked at it yet. |
| `Planning` | An implementation plan is being written, or is waiting on you. |
| `Ready` | Plan approved, nothing open. A build agent can start unattended. |
| `In Progress` | Being built. |
| `In Review` | Pull request open. |
| `Done` | Merged. Not set by hand — closing the issue moves it. |

A new issue is **not added to the board automatically**, so filing one is not
finished until its fields are set. See the skill for the script.

## The planning hand-off

Bug, Feature and Task go through Planning. Documentation and Epic do not — they
move `Backlog → Ready` directly, since a documentation issue's Detail field
already says what to change and an epic's work happens in its children.

```
BACKLOG      filed, nobody has looked
  │
  ├─ Documentation, Epic ─────────────────────┐
  │                                           │
PLANNING     an agent drafts the plan         │
             no label      → still drafting   │
             !Needs Decision                  │
             !Needs Design  → agent is stuck  │
             !Needs Research                  │
             !Needs Approval → plan is done,  │
                               awaiting yes   │
  │  human approves; agent removes the label  │
  ▼                                           │
READY        approved and startable ◄─────────┘
  ▼
IN PROGRESS  being built
  ▼
IN REVIEW    pull request open
  ▼
DONE         merged
```

**The agent drafts the plan; the human approves it.** An issue is filed with
only the sections above the `---` rule — the reporter's account of what is wrong
or wanted. Below that rule sit `Implementation Plan` and `Implementation
Questions`, which an agent fills in during Planning after reading the code.

The plan exists so that whoever builds needs no conversation: the template says
"no room for interpretation or questions when starting", and that is the test of
whether a plan is finished. Anything the agent cannot settle alone goes under
`Implementation Questions` with the matching `!` label.

When the plan is complete, the agent applies `!Needs Approval`. **Nothing reaches
a build agent without an explicit human yes.** On approval the agent removes the
label and moves the issue to `Ready`.

## Referring to issues from commits and pull requests

**Closing keywords belong in the pull request description, not in a commit
message.** A squash merge rewrites the commit message, so a `Closes #N` written
in a commit may not survive into what lands on `main`. The PR body is read by
GitHub at merge time regardless of merge strategy. Commits on the branch say
`Refs #N`; the PR that carries them says `Closes #N`.

`Refs #N` is right for work no check exercises — a change whose only verification
is a person looking at it on GitHub, or one issue advanced by several separate
pull requests. CI runs on every pull request, so "the platform has to render it"
is not itself a reason: the workflow actually runs and the templates actually
render. Judge by whether the PR demonstrates the work.

**Check the number exists before you write it.** A `Closes #N` pointing at a
number nobody has used yet will silently close whatever unrelated issue is
created with that number later:

```bash
gh issue view <N> --repo KeyboardCowboy/github-advanced-insights --json number
```

If you are filing an issue and fixing it in the same stretch of work, create the
issue first so you are referring to a number that exists.
