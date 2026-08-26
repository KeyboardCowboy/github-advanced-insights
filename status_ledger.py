#!/usr/bin/env python3
"""Every name a board's Status column has been known by.

GitHub records a status change as the column's *name at the time*, as a bare
string. `ProjectV2ItemStatusChangedEvent` exposes `status` and `previousStatus`
and nothing else -- no option id, and there is no other event type carrying one.
Options themselves do have stable ids, and a rename keeps the id, but that id
never appears in the history.

So renaming a column silently orphans every event recorded under its old name.
A report measuring that column then finds no entry event for any ticket whose
last move predates the rename, drops them all into `unknown`, and reports a
count far below what the board shows. That was #61: a column renamed from
"Todo" to "Backlog" halved its own report, and the page blamed history
"predating status tracking" -- which was wrong, the events were there and fine.

The API cannot repair that after the fact; the link simply is not in the data.
What it can do is stop the next one, by writing down what the tool saw. Every
fetch records the board's current option ids and names here, so a later rename
is a fact rather than a guess: option `f75ad846` was "Todo" in August and is
"Backlog" now, therefore the same column, therefore the same report.

**This file is meant to be edited by hand.** A rename that happened before the
tool first saw a board is invisible to it, and the only thing that can supply it
is a person who remembers. Add the old name to the front of that option's list
and the next fetch picks it up. Written as a plain list, oldest first, for
exactly that reason.

Shareable: these are facts about a board, not about whoever is reading it.
"""
import json

import workspace

# Keys beginning with an underscore are notes for whoever opens the file, not
# data. JSON has nowhere else to put them.
NOTE = (
    "Names each Status column has been known by, oldest first, keyed by the "
    "board id and then by GitHub's option id. Written on every fetch. Safe to "
    "edit: to teach the tool about a rename that happened before it first saw "
    "this board, add the old name to the front of that option's list."
)

def empty():
    """A fresh, empty ledger.

    Built per call rather than copied from a module-level constant: `record`
    mutates the document it is handed, and a shallow copy of a shared one would
    leave every caller writing into the same `boards` dict.
    """
    return {"_note": NOTE, "boards": {}}


def load():
    """The ledger, or an empty one. A missing file is the normal first run."""
    path = workspace.STATUS_HISTORY_PATH
    if not path.exists():
        return empty()
    try:
        document = json.loads(path.read_text())
    except json.JSONDecodeError:
        # Hand-edited into invalid JSON. Losing the ledger degrades reports
        # quietly; refusing to run says so while the mistake is still fresh.
        raise ValueError(
            f"{workspace.short_path(path)} is not valid JSON. Fix it, or delete "
            f"it to start a new ledger -- the current names are re-recorded on "
            f"the next fetch, though any hand-added former names are lost."
        )
    document.setdefault("boards", {})
    return document


def save(document):
    document["_note"] = NOTE
    workspace.STATUS_HISTORY_PATH.write_text(json.dumps(document, indent=2) + "\n")


def record(project_id, options):
    """Note the board's current option names, and return the updated ledger.

    Only writes when something is new, so a fetch that changes nothing leaves
    the file's timestamp alone and a shared workspace sees no spurious diff.
    """
    document = load()
    board = document["boards"].setdefault(project_id, {})

    changed = False
    for option in options:
        names = board.setdefault(option["id"], [])
        if option["name"] not in names:
            # Appended, so the list reads oldest first and the live name is last.
            names.append(option["name"])
            changed = True

    if changed:
        save(document)
    return document


def names_for_status(document, project_id, options, status):
    """Every name the column currently called `status` has been known by.

    `options` is the board's live option list, so the current name is correct
    even on the very first fetch, before the ledger holds anything.

    A former name that some *other* column uses today is dropped. A board that
    renamed "Todo" to "Backlog" and later created a fresh "Todo" would otherwise
    hand both columns' history to one report, and events describing the new
    Todo would be read as entries into Backlog.
    """
    live = {option["name"]: option["id"] for option in options}
    option_id = live.get(status)
    if option_id is None:
        # The report measures a column this board does not have. That is a
        # broken report, reported elsewhere; here it just means no aliases.
        return [status]

    taken = {name for name, oid in live.items() if oid != option_id}
    known = (document.get("boards", {}).get(project_id, {}).get(option_id, []))

    names = [name for name in known if name not in taken]
    if status not in names:
        names.append(status)
    return names
