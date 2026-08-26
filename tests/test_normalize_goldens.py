"""normalize must reproduce its golden output exactly, for every fixture.

This is the broadest test in the suite. One comparison covers every stat, bin,
row, note and label at once, so a change nobody thought to assert on is still
caught.

A failure here is not automatically a stale golden. If the diff shows ages
shifting, someone has reintroduced a clock into the age calculation, which is the
bug #2 fixed. Read the diff before reaching for --update-goldens.
"""
import json
import unittest

from tests.helpers import EXPECTED, FIXTURE_SLUGS, TemporaryWorkspace, run_cli


class NormalizeGoldens(unittest.TestCase):

    def test_every_fixture_matches_its_golden(self):
        for slug in FIXTURE_SLUGS:
            with self.subTest(fixture=slug), TemporaryWorkspace() as workspace:
                result = run_cli("normalize", slug, workspace=workspace)
                self.assertEqual(result.returncode, 0,
                                 f"normalize failed:\n{result.stderr}")

                produced = json.loads(
                    (workspace / "cache" / f"{slug}-view-model.json").read_text())
                golden = json.loads(
                    (EXPECTED / f"{slug}-view-model.json").read_text())
                self.assertEqual(produced, golden,
                                 f"{slug} no longer matches its golden")

    def test_a_cache_written_before_the_status_ledger_still_normalizes(self):
        """Raw files predating #61 have no `measure_status_names` key.

        Everyone upgrading has a cache full of them, and normalize is the stage
        that runs without a network -- so it must not demand a re-fetch to work
        at all. The column's current name is what those files were built with,
        and it is the right fallback.
        """
        with TemporaryWorkspace() as workspace:
            path = workspace / "cache" / "baseline-raw.json"
            raw = json.loads(path.read_text())
            del raw["measure_status_names"]
            path.write_text(json.dumps(raw))

            result = run_cli("normalize", "baseline", workspace=workspace)
            self.assertEqual(result.returncode, 0,
                             f"normalize failed on a pre-ledger cache:\n{result.stderr}")

            produced = json.loads(
                (workspace / "cache" / "baseline-view-model.json").read_text())
            golden = json.loads((EXPECTED / "baseline-view-model.json").read_text())
            # Identical, not merely non-empty: baseline's column was never
            # renamed, so the alias set adds nothing and must change nothing.
            self.assertEqual(produced, golden)

    def test_a_renamed_column_keeps_the_tickets_that_predate_the_rename(self):
        """#61: the report emptied itself when a column was renamed.

        GitHub stores the column's name of the day in each event, so after a
        rename the old events name a column the board no longer has. Matching on
        the current name alone dropped every ticket that arrived before the
        rename -- half the report, silently, with a note blaming history that
        "predates status tracking" when the events were there and fine.
        """
        with TemporaryWorkspace() as workspace:
            run_cli("normalize", "renamed-column", workspace=workspace)
            model = json.loads(
                (workspace / "cache" / "renamed-column-view-model.json").read_text())

        # Two filed under the old name, one under the new. All three counted.
        self.assertEqual([r["number"] for r in model["rows"]], [501, 502, 503])
        self.assertEqual(model["unknown"], [])
        self.assertEqual(model["stats"][0]["value"], "3")

        # And the reader is told, because the number rests on a rename the tool
        # was told about rather than one the API can confirm.
        renamed = [n for n in model["copy"]["notes"] if "renamed" in n.lower()]
        self.assertEqual(len(renamed), 1, model["copy"]["notes"])
        self.assertIn('"Todo"', renamed[0])

    def test_every_fixture_has_a_golden(self):
        # A fixture added without a golden would otherwise be silently untested.
        missing = [s for s in FIXTURE_SLUGS
                   if not (EXPECTED / f"{s}-view-model.json").exists()]
        self.assertEqual(missing, [], "fixtures with no golden")

    def test_running_twice_produces_identical_output(self):
        # The property that makes goldens viable at all: same input, same output,
        # no matter when it runs.
        with TemporaryWorkspace() as workspace:
            run_cli("normalize", "baseline", workspace=workspace)
            first = (workspace / "cache" / "baseline-view-model.json").read_text()
            run_cli("normalize", "baseline", workspace=workspace)
            second = (workspace / "cache" / "baseline-view-model.json").read_text()
        self.assertEqual(first, second, "normalize is not deterministic")


if __name__ == "__main__":
    unittest.main()
