"""The record of what each Status column has been called (#61).

GitHub writes a column's *name of the day* into every status-change event and
never the option id, so renaming a column orphans its whole history: the events
name something the board no longer has. Options do keep their ids across a
rename, but that id is nowhere in the timeline, so the connection has to be one
the tool wrote down for itself.

These cover the writing down, and the one case where a former name must be
ignored rather than trusted.
"""
import json
import tempfile
import unittest
from pathlib import Path

import tests.helpers  # noqa: F401  -- points the tool at the fixtures; must precede the imports below
import status_ledger
import workspace


def options(*pairs):
    """The board's live option list, as the fetch query returns it."""
    return [{"id": option_id, "name": name} for option_id, name in pairs]


class Recording(unittest.TestCase):
    """`record` writes to the workspace, so each test gets its own."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "status-history.json"
        # Resolved through the module at call time, so redirecting it here keeps
        # the committed fixture workspace untouched.
        self._real = workspace.STATUS_HISTORY_PATH
        workspace.STATUS_HISTORY_PATH = self.path

    def tearDown(self):
        workspace.STATUS_HISTORY_PATH = self._real
        self._tmp.cleanup()

    def test_a_missing_file_is_a_first_run_not_an_error(self):
        self.assertEqual(status_ledger.load()["boards"], {})

    def test_the_current_names_are_written_down(self):
        status_ledger.record("board", options(("o1", "Backlog"), ("o2", "Done")))
        stored = json.loads(self.path.read_text())["boards"]["board"]
        self.assertEqual(stored, {"o1": ["Backlog"], "o2": ["Done"]})

    def test_a_rename_appends_rather_than_replaces(self):
        """The whole point: the old name has to survive to match old events."""
        status_ledger.record("board", options(("o1", "Todo")))
        status_ledger.record("board", options(("o1", "Backlog")))
        stored = json.loads(self.path.read_text())["boards"]["board"]
        # Oldest first, so the live name is last and the file reads as a history.
        self.assertEqual(stored["o1"], ["Todo", "Backlog"])

    def test_recording_the_same_names_twice_changes_nothing(self):
        status_ledger.record("board", options(("o1", "Backlog")))
        first = self.path.read_text()
        status_ledger.record("board", options(("o1", "Backlog")))
        self.assertEqual(self.path.read_text(), first)

    def test_an_unchanged_ledger_is_not_rewritten_at_all(self):
        # A shared workspace should not show a diff for a fetch that learnt
        # nothing, and the file's timestamp is the cheapest way to see that.
        status_ledger.record("board", options(("o1", "Backlog")))
        before = self.path.stat().st_mtime_ns
        status_ledger.record("board", options(("o1", "Backlog")))
        self.assertEqual(self.path.stat().st_mtime_ns, before)

    def test_boards_do_not_share_a_namespace(self):
        # Option ids are unique per board in practice, but a report reads one
        # board and must not inherit another's names if they ever collide.
        status_ledger.record("one", options(("o1", "Todo")))
        status_ledger.record("two", options(("o1", "Icebox")))
        document = status_ledger.load()
        self.assertEqual(document["boards"]["one"]["o1"], ["Todo"])
        self.assertEqual(document["boards"]["two"]["o1"], ["Icebox"])

    def test_a_hand_edited_file_that_is_not_json_says_so(self):
        """It is meant to be edited by hand, so it will sometimes be broken.

        Silently starting a fresh ledger would drop former names nobody can
        recover, and the reports would quietly shrink again.
        """
        self.path.write_text("{ not json")
        with self.assertRaises(ValueError) as caught:
            status_ledger.load()
        self.assertIn("status-history.json", str(caught.exception))


class ResolvingNames(unittest.TestCase):
    """`names_for_status` is pure, so these need no workspace."""

    def ledger(self, board):
        return {"boards": {"board": board}}

    def test_an_empty_ledger_yields_just_the_current_name(self):
        names = status_ledger.names_for_status(
            self.ledger({}), "board", options(("o1", "Backlog")), "Backlog")
        self.assertEqual(names, ["Backlog"])

    def test_a_renamed_column_offers_both_names(self):
        names = status_ledger.names_for_status(
            self.ledger({"o1": ["Todo", "Backlog"]}),
            "board", options(("o1", "Backlog")), "Backlog")
        self.assertEqual(names, ["Todo", "Backlog"])

    def test_a_former_name_reused_by_another_column_is_dropped(self):
        """The case that would silently corrupt ages.

        "Todo" was renamed to "Backlog", and later a *new* Todo column was
        created. An event saying "Todo" is now ambiguous, and reading it as an
        entry into Backlog would age tickets from a column they never sat in.
        The current name still resolves; only the reused alias is refused.
        """
        names = status_ledger.names_for_status(
            self.ledger({"o1": ["Todo", "Backlog"], "o2": ["Todo"]}),
            "board", options(("o1", "Backlog"), ("o2", "Todo")), "Backlog")
        self.assertEqual(names, ["Backlog"])

    def test_the_new_column_keeps_its_own_name(self):
        # The other half of the case above: the reused name is still valid for
        # the column that actually holds it now.
        names = status_ledger.names_for_status(
            self.ledger({"o1": ["Todo", "Backlog"], "o2": ["Todo"]}),
            "board", options(("o1", "Backlog"), ("o2", "Todo")), "Todo")
        self.assertEqual(names, ["Todo"])

    def test_a_status_the_board_no_longer_has_resolves_to_itself(self):
        # A report pointing at a deleted column is broken, and reported as such
        # elsewhere. It must not pick up aliases from an unrelated option.
        names = status_ledger.names_for_status(
            self.ledger({"o1": ["Todo", "Backlog"]}),
            "board", options(("o1", "Backlog")), "In Review")
        self.assertEqual(names, ["In Review"])

    def test_an_unknown_board_is_not_an_error(self):
        names = status_ledger.names_for_status(
            self.ledger({}), "never-fetched", options(("o1", "Backlog")), "Backlog")
        self.assertEqual(names, ["Backlog"])


if __name__ == "__main__":
    unittest.main()
