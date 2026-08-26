"""The report page: switching reports and the sidebar scope filters.

This page is the one users spend their time on, and almost all of it is built by
JavaScript from a view model — the served HTML is a shell. Nothing below the
template can be checked without running it.

The scope filters need a workspace bigger than the fixtures ship with: a filter
over a single value stays hidden, on the reasoning that a choice of one is not a
choice. So `prepare_workspace` builds the multi-account, multi-board situation
those controls exist for.
"""
import json
import unittest

from tests.browser import fake_github
from tests.browser.harness import FIXTURE_REPORTS, BrowserTest, expect


class ReportSwitching(BrowserTest):
    PREBUILD_REPORTS = ("baseline", "overflow", "empty")

    def setUp(self):
        super().setUp()
        self.goto("/")

    def test_the_page_renders_without_throwing(self):
        self.assertNoPageErrors()
        self.assertEqual(self.page.locator("h1").first.text_content(),
                         "Work Item Age by Status")

    def test_the_sidebar_lists_every_report(self):
        slugs = self.page.locator(".report-link").evaluate_all(
            "els => els.map(e => e.dataset.slug)")
        self.assertEqual(sorted(slugs),
                         ["baseline", "batch-day", "empty", "multi-repo",
                          "no-entry-event", "overflow", "renamed-column"])

    def test_selecting_a_report_draws_its_data(self):
        self.page.click('.report-link[data-slug="overflow"]')
        # `aria-current` flips when the sidebar redraws, which happens before
        # the view model arrives -- it means "selected", not "drawn", and
        # asserting straight after it reads the previous report's chart. The
        # polling assertion waits for the render instead.
        #
        # The overflow fixture exists to produce a trailing bucket, so "5+"
        # appearing in the SVG means this report was drawn and not the last one.
        expect(self.page.locator("#histogram")).to_contain_text("5+")

    def test_the_composed_filter_is_shown_to_the_reader(self):
        self.page.click('.report-link[data-slug="baseline"]')
        line = self.page.locator("#filter-line")
        line.wait_for(state="visible")
        self.assertIn('status:"In Progress"', line.text_content())

    def test_a_report_with_no_data_says_so_rather_than_failing(self):
        # 'batch-day' is deliberately not prebuilt, so it has never been fetched.
        self.page.click('.report-link[data-slug="batch-day"]')
        self.page.wait_for_function(
            "() => document.body.innerText.toLowerCase().includes('no data')"
            " || document.body.innerText.toLowerCase().includes('not fetched')")
        self.assertNoPageErrors()

    def test_an_empty_report_renders_zeros_rather_than_breaking(self):
        self.page.click('.report-link[data-slug="empty"]')
        self.page.locator(
            '.report-link[data-slug="empty"][aria-current="true"]').wait_for()
        self.assertNoPageErrors()


class ScopeFilters(BrowserTest):
    """Two accounts and two boards, which is the smallest setup that shows them."""

    PREBUILD_REPORTS = ("baseline", "overflow")

    @classmethod
    def prepare_workspace(cls):
        cls.write_workspace_json("accounts.json", {
            "accounts": [
                {"id": "work", "label": "Work", "gh_account": "octocat"},
                {"id": "personal", "label": "Personal", "gh_account": "hubot"},
            ],
            "default_account": "work",
        })
        cls.write_workspace_json("projects.json", {
            "projects": [
                {"id": "acme-board", "label": "Acme Delivery", "account": "work",
                 "owner": "acme", "owner_type": "organization", "project_number": 1},
                {"id": "beta-board", "label": "Beta Platform", "account": "personal",
                 "owner": "acme", "owner_type": "organization", "project_number": 7},
            ],
            "default_project": "acme-board",
        })
        # One report on the second board, so filtering has something to hide.
        definition = json.loads(
            (cls.workspace / "definitions" / "baseline.json").read_text())
        definition["project"] = "beta-board"
        definition["copy"] = {"title": "Beta Report"}
        (cls.workspace / "definitions" / "beta-report.json").write_text(
            json.dumps(definition))

    def setUp(self):
        super().setUp()
        self.goto("/")

    def visible_slugs(self):
        return self.page.locator(".report-link").evaluate_all(
            "els => els.map(e => e.dataset.slug)")

    def test_both_filters_appear_when_there_is_a_choice(self):
        self.assertNoPageErrors()
        self.assertTrue(self.page.locator("#scope-account").is_visible())
        self.assertTrue(self.page.locator("#scope-project").is_visible())

    def test_the_board_dropdown_offers_no_all(self):
        """#41: pooling boards produces a list you cannot read.

        A report's title says which column it measures, never which board it
        came from, so two boards each with an "In Progress" report give the
        reader two identical-looking entries and no way to tell them apart.
        """
        options = self.page.locator("#scope-project option").all_text_contents()
        self.assertNotIn("All", options)
        self.assertEqual(sorted(options), ["Acme Delivery", "Beta Platform"])

    def test_the_account_dropdown_still_offers_all(self):
        # Accounts are named on every board, so pooling them stays readable.
        self.assertIn("All", self.page.locator("#scope-account option").all_text_contents())

    def test_a_board_is_selected_from_the_start(self):
        # There is no unscoped state to land in, so the opening view is the
        # board of the report being shown.
        expect(self.page.locator("#scope-project")).to_have_value("acme-board")
        self.assertNotIn("beta-report", self.visible_slugs())

    def test_switching_boards_switches_the_list(self):
        self.page.select_option("#scope-project", "beta-board")
        expect(self.page.locator(".report-link")).to_have_count(1)
        self.assertEqual(self.visible_slugs(), ["beta-report"])

        self.page.select_option("#scope-project", "acme-board")
        expect(self.page.locator(".report-link")).to_have_count(FIXTURE_REPORTS)
        self.assertNotIn("beta-report", self.visible_slugs())

    def test_filtering_by_account_narrows_to_that_accounts_boards(self):
        self.page.select_option("#scope-account", "personal")
        expect(self.page.locator(".report-link")).to_have_count(1)
        self.assertEqual(self.visible_slugs(), ["beta-report"])

    def test_narrowing_the_account_clears_an_orphaned_project(self):
        """Otherwise the two filters can contradict each other and show nothing.

        Selecting a board, then an account that board does not belong to, would
        leave an impossible pair selected and an empty list with no clue why.
        """
        self.page.select_option("#scope-project", "beta-board")
        self.page.select_option("#scope-account", "work")

        # Work owns exactly one board, so the project filter disappears
        # entirely rather than falling back to "All": a choice of one is not a
        # choice. What matters is that the stale beta-board selection did not
        # survive to combine with it and show nothing.
        expect(self.page.locator("#scope-project")).to_have_count(0)
        expect(self.page.locator(".report-link")).not_to_have_count(0)
        self.assertNotIn("beta-report", self.visible_slugs())

    def test_filtering_away_the_open_report_switches_to_one_in_scope(self):
        """Otherwise the chart shows a report the sidebar no longer lists.

        It is also what lets a filter survive: the remembered report is then
        always one the remembered filter can show, so the two do not contradict
        each other on the next load.
        """
        self.page.click('.report-link[data-slug="overflow"]')
        expect(self.page.locator(
            '.report-link[data-slug="overflow"][aria-current="true"]')).to_have_count(1)

        self.page.select_option("#scope-project", "beta-board")
        expect(self.page.locator(".report-link")).to_have_count(1)
        expect(self.page.locator(
            '.report-link[data-slug="beta-report"][aria-current="true"]')).to_have_count(1)

    def test_widening_the_account_to_all_offers_every_board(self):
        # "All" survives on Account, and widening it puts both boards back on
        # offer without pooling their reports into one list.
        self.page.select_option("#scope-account", "personal")
        expect(self.page.locator("#scope-project")).to_have_count(0)

        self.page.select_option("#scope-account", "")
        expect(self.page.locator("#scope-project option")).to_have_count(2)


class RememberedScope(BrowserTest):
    """The filters have to survive a round trip to Settings and back (#23).

    Same two accounts and boards as ScopeFilters: without a real choice the
    controls do not render and there is nothing to remember.
    """

    PREBUILD_REPORTS = ("baseline",)

    prepare_workspace = ScopeFilters.__dict__["prepare_workspace"]

    def visible_slugs(self):
        return self.page.locator(".report-link").evaluate_all(
            "els => els.map(e => e.dataset.slug)")

    def test_a_filter_survives_leaving_the_page_and_coming_back(self):
        self.goto("/")
        self.page.select_option("#scope-project", "beta-board")
        expect(self.page.locator(".report-link")).to_have_count(1)
        # Filtering moves the selection into the filter, so the stored report
        # and the stored filter agree rather than contradicting on return.
        expect(self.page.locator(
            '.report-link[data-slug="beta-report"][aria-current="true"]')
        ).to_have_count(1)

        # The actual journey from the report: Settings, then back.
        self.goto("/settings")
        self.goto("/")

        expect(self.page.locator("#scope-project")).to_have_value("beta-board")
        self.assertEqual(self.visible_slugs(), ["beta-report"])

    def test_switching_back_is_remembered_too(self):
        # Returning to the board you started on is as deliberate as leaving it,
        # so it has to stick rather than being read as "nothing saved yet".
        self.goto("/")
        self.page.select_option("#scope-project", "beta-board")
        expect(self.page.locator(".report-link")).to_have_count(1)
        self.page.select_option("#scope-project", "acme-board")
        expect(self.page.locator(".report-link")).to_have_count(FIXTURE_REPORTS)

        self.goto("/")
        expect(self.page.locator("#scope-project")).to_have_value("acme-board")
        self.assertNotIn("beta-report", self.visible_slugs())

    def test_a_board_that_no_longer_exists_resolves_to_the_one_on_screen(self):
        """A board can be deleted in Settings between visits.

        Restoring it blindly would match nothing and show an empty sidebar with
        no explanation -- a working tool that looks broken. With no "All" to
        fall back to, it resolves to the board of the report being shown.
        """
        self.goto("/")
        self.page.evaluate(
            "localStorage.setItem('ticket-aging:scope',"
            " JSON.stringify({account: null, project: 'board-that-was-deleted'}))")
        self.goto("/")

        expect(self.page.locator("#scope-project")).to_have_value("acme-board")
        expect(self.page.locator(".report-link")).not_to_have_count(0)
        self.assertNoPageErrors()

    def test_a_corrupt_stored_filter_is_ignored_rather_than_thrown_on(self):
        self.goto("/")
        self.page.evaluate(
            "localStorage.setItem('ticket-aging:scope', 'not json at all')")
        self.goto("/")

        expect(self.page.locator(".report-link")).not_to_have_count(0)
        self.assertNoPageErrors()

    def test_a_remembered_scope_that_would_hide_the_remembered_report_gives_way(self):
        """Both are remembered, and they can contradict each other.

        The report wins: it is what the reader came back for, and a narrowing
        set on an earlier visit is easy to have forgotten. Losing the report
        instead would look like it had been deleted. The scope moves to that
        report's board rather than opening up, since there is nowhere open to
        move to.
        """
        self.goto("/")
        self.page.evaluate(
            "localStorage.setItem('ticket-aging:last-report', 'overflow')")
        self.page.evaluate(
            "localStorage.setItem('ticket-aging:scope',"
            " JSON.stringify({account: null, project: 'beta-board'}))")
        self.goto("/")

        # 'overflow' lives on acme-board, so the beta-board scope would hide it.
        expect(self.page.locator(
            '.report-link[data-slug="overflow"][aria-current="true"]')).to_have_count(1)
        expect(self.page.locator("#scope-project")).to_have_value("acme-board")

    def test_resolving_that_conflict_is_persisted_not_just_applied(self):
        # Otherwise the same contradiction is resolved again on every load, and
        # the stored filter stays permanently at odds with what is on screen.
        self.goto("/")
        self.page.evaluate(
            "localStorage.setItem('ticket-aging:last-report', 'overflow')")
        self.page.evaluate(
            "localStorage.setItem('ticket-aging:scope',"
            " JSON.stringify({account: null, project: 'beta-board'}))")
        self.goto("/")
        # Wait for boot to settle before reading storage: goto returns on load,
        # and boot resolves the conflict asynchronously after that.
        expect(self.page.locator("#scope-project")).to_have_value("acme-board")

        stored = self.page.evaluate(
            "JSON.parse(localStorage.getItem('ticket-aging:scope'))")
        self.assertEqual(stored["project"], "acme-board", stored)


class SingleOptionReadout(BrowserTest):
    """One account and one board — the fixture workspace as it ships.

    Previously both controls rendered as nothing here, so the sidebar said
    nothing about which board the reports came from and changed shape depending
    on how many accounts happened to be configured (#40).
    """

    PREBUILD_REPORTS = ("baseline",)

    def setUp(self):
        super().setUp()
        self.goto("/")

    def test_the_only_project_is_named_rather_than_hidden(self):
        expect(self.page.locator("#scope-project-fixed")).to_have_text("Acme Delivery")

    def test_it_is_a_statement_not_a_dropdown(self):
        # A select with one option invites a choice that does not exist.
        expect(self.page.locator("#scope-project")).to_have_count(0)

    def test_the_label_is_still_there(self):
        # A heading since #43 gave the sidebar a real outline, but the point is
        # unchanged: the reader is told which half of the scope this names.
        headings = self.page.locator("#scope-filters h2").all_text_contents()
        self.assertIn("Project", headings)

    def test_the_reports_are_not_filtered_by_it(self):
        # The readout describes the scope; it does not narrow anything, because
        # with one value there is nothing to narrow to.
        expect(self.page.locator(".report-link")).to_have_count(FIXTURE_REPORTS)
        self.assertNoPageErrors()


class ReadoutAndControlTogether(BrowserTest):
    """Two boards on one account: a real choice of board, none of account."""

    PREBUILD_REPORTS = ("baseline",)

    @classmethod
    def prepare_workspace(cls):
        cls.write_workspace_json("accounts.json", {
            "accounts": [{"id": "work", "label": "Work", "gh_account": "octocat"}],
            "default_account": "work",
        })
        cls.write_workspace_json("projects.json", {
            "projects": [
                {"id": "acme-board", "label": "Acme Delivery", "account": "work",
                 "owner": "acme", "owner_type": "organization", "project_number": 1},
                {"id": "beta-board", "label": "Beta Platform", "account": "work",
                 "owner": "acme", "owner_type": "organization", "project_number": 7},
            ],
            "default_project": "acme-board",
        })
        definition = json.loads(
            (cls.workspace / "definitions" / "baseline.json").read_text())
        definition["project"] = "beta-board"
        definition["copy"] = {"title": "Beta Report"}
        (cls.workspace / "definitions" / "beta-report.json").write_text(
            json.dumps(definition))

    def setUp(self):
        super().setUp()
        self.goto("/")

    def test_the_single_account_reads_out_while_the_boards_stay_a_dropdown(self):
        expect(self.page.locator("#scope-account-fixed")).to_have_text("Work")
        expect(self.page.locator("#scope-account")).to_have_count(0)
        expect(self.page.locator("#scope-project")).to_have_count(1)

    def test_the_board_dropdown_still_filters(self):
        self.page.select_option("#scope-project", "beta-board")
        expect(self.page.locator(".report-link")).to_have_count(1)
        self.assertNoPageErrors()


class ReorderingReports(BrowserTest):
    """Dragging and Alt+arrow both reorder, and both persist (#14).

    Ordering previously meant opening each report's form and editing a relative
    integer, which is a poor way to express "this one goes above that one".
    """

    PREBUILD_REPORTS = ("baseline",)

    def setUp(self):
        super().setUp()
        self.goto("/")

    def slugs(self):
        return self.page.locator(".report-link").evaluate_all(
            "els => els.map(e => e.dataset.slug)")

    def order_on_disk(self):
        """What the definitions say, which is the thing that has to change."""
        definitions = {}
        for path in (self.workspace / "definitions").glob("*.json"):
            definitions[path.stem] = json.loads(path.read_text())["order"]
        return [slug for slug, _ in sorted(definitions.items(), key=lambda kv: (kv[1], kv[0]))]

    def test_the_links_advertise_that_they_can_be_dragged(self):
        expect(self.page.locator('.report-link[draggable="true"]')).to_have_count(FIXTURE_REPORTS)

    def test_dragging_a_report_upwards_moves_it(self):
        # Source and target come from the list as it stands. The class shares
        # one workspace, so naming fixed slugs would make this pass or fail
        # depending on what an earlier test left behind.
        before = self.slugs()
        last, first = before[-1], before[0]
        self.page.locator(f'.report-link[data-slug="{last}"]').drag_to(
            self.page.locator(f'.report-link[data-slug="{first}"]'))

        expect(self.page.locator(".report-link").first).to_have_attribute(
            "data-slug", last)
        self.assertNotEqual(self.slugs(), before)

    def test_a_drag_is_persisted_not_just_drawn(self):
        # The whole point: it has to survive the page, which is what editing the
        # order field by hand used to be for.
        before = self.slugs()
        last, first = before[-1], before[0]
        self.page.locator(f'.report-link[data-slug="{last}"]').drag_to(
            self.page.locator(f'.report-link[data-slug="{first}"]'))
        expect(self.page.locator(".report-link").first).to_have_attribute(
            "data-slug", last)

        self.assertEqual(self.order_on_disk()[0], last)
        self.goto("/")
        self.assertEqual(self.slugs()[0], last)

    def test_alt_arrow_reorders_without_a_pointer(self):
        """Drag is the only other way in, which excludes keyboard users.

        Alt rather than a bare arrow, because the plain arrows already move
        between reports.
        """
        second = self.slugs()[1]
        self.page.locator(f'.report-link[data-slug="{second}"]').focus()
        self.page.keyboard.press("Alt+ArrowUp")

        expect(self.page.locator(".report-link").first).to_have_attribute(
            "data-slug", second)
        self.assertEqual(self.order_on_disk()[0], second)

    def test_alt_arrow_keeps_focus_on_the_report_that_moved(self):
        # The list is redrawn, so the focused element is destroyed underneath
        # the keystroke. Losing focus to the body would end the interaction
        # after one press.
        second = self.slugs()[1]
        self.page.locator(f'.report-link[data-slug="{second}"]').focus()
        self.page.keyboard.press("Alt+ArrowUp")

        expect(self.page.locator(".report-link").first).to_have_attribute(
            "data-slug", second)
        self.assertEqual(
            self.page.evaluate("document.activeElement.dataset.slug"), second)

    def test_alt_arrow_at_the_end_of_the_list_does_nothing(self):
        before = self.slugs()
        self.page.locator(f'.report-link[data-slug="{before[0]}"]').focus()
        self.page.keyboard.press("Alt+ArrowUp")
        self.assertEqual(self.slugs(), before)
        self.assertNoPageErrors()

    def test_reordering_does_not_change_which_report_is_open(self):
        # Moving a report in the list is not a request to read it.
        self.page.click('.report-link[data-slug="overflow"]')
        expect(self.page.locator(
            '.report-link[data-slug="overflow"][aria-current="true"]')).to_have_count(1)

        first = self.slugs()[0]
        self.page.locator(f'.report-link[data-slug="{first}"]').focus()
        self.page.keyboard.press("Alt+ArrowDown")

        expect(self.page.locator(
            '.report-link[data-slug="overflow"][aria-current="true"]')).to_have_count(1)


class ProjectDashboard(BrowserTest):
    """A board-level view sitting above the reports (#43).

    Every report answers "how long has work waited in *this* column". The
    questions that cut across columns have no column to belong to, so they get
    a view of their own rather than a sixth report.
    """

    PREBUILD_REPORTS = ("baseline",)

    def setUp(self):
        super().setUp()
        self.goto("/")

    def test_the_sidebar_outline_says_what_is_under_what(self):
        """Account and Project name the board; Dashboard and Reports are the
        two ways to look at it, so they sit a level below."""
        outline = self.page.locator(".sidebar h2, .sidebar h3").evaluate_all(
            "els => els.map(e => e.tagName + ':' + e.textContent.trim())")
        self.assertEqual(outline,
                         ["H2:Account", "H2:Project", "H3:Dashboard", "H3:Reports"])

    def test_the_board_selector_is_still_named_for_assistive_tech(self):
        # The visible text became a heading, which would otherwise take the
        # control's accessible name away with it.
        heading = self.page.locator("#scope-project-fixed")
        expect(heading).to_have_count(1)

    def test_the_report_sections_keep_their_spacing(self):
        """Wrapping the report in a view silently removed the gaps.

        The sections were direct children of `.wrap` and took the column gap
        from it. Putting a view between them made them grandchildren, so the
        gap stopped applying and the filter, stat tiles and chart ran together
        with nothing to separate them. Nothing errored -- it just looked wrong,
        which is why it wants a test rather than a careful eye.
        """
        self.page.click('.report-link[data-slug="baseline"]')
        expect(self.page.locator("#stats")).to_be_visible()

        measured = self.page.evaluate("""() => {
          const stats = document.getElementById('stats');
          const chart = stats.nextElementSibling;
          return Math.round(chart.getBoundingClientRect().top
                            - stats.getBoundingClientRect().bottom);
        }""")
        self.assertGreater(measured, 8,
                           "the stat tiles and the chart are touching")

    def test_the_hidden_view_stays_hidden(self):
        # Giving the views `display: flex` for that gap would otherwise beat the
        # hidden attribute and render both at once.
        expect(self.page.locator("#dashboard-view")).to_be_hidden()
        self.assertEqual(
            self.page.evaluate(
                "getComputedStyle(document.getElementById('dashboard-view')).display"),
            "none")

    def test_opening_the_dashboard_replaces_the_report(self):
        self.page.click("#dashboard-link")
        expect(self.page.locator("#dashboard-view")).to_be_visible()
        expect(self.page.locator("#report-view")).to_be_hidden()
        expect(self.page.locator("#dashboard-title")).to_have_text(
            "Acme Delivery overview")

    def test_refresh_and_edit_are_hidden_on_the_dashboard(self):
        # Both act on a single report, and there is no single report here.
        self.page.click("#dashboard-link")
        expect(self.page.locator("#controls")).to_be_hidden()

    def test_choosing_a_report_comes_back_to_the_report_view(self):
        self.page.click("#dashboard-link")
        expect(self.page.locator("#dashboard-view")).to_be_visible()

        self.page.click('.report-link[data-slug="baseline"]')
        expect(self.page.locator("#report-view")).to_be_visible()
        expect(self.page.locator("#dashboard-view")).to_be_hidden()
        expect(self.page.locator("#controls")).to_be_visible()

    def test_the_dashboard_is_where_you_left_it(self):
        # Same reasoning as the remembered report and scope: coming back from
        # Settings should not undo a deliberate choice.
        self.page.click("#dashboard-link")
        expect(self.page.locator("#dashboard-view")).to_be_visible()

        self.goto("/settings")
        self.goto("/")
        expect(self.page.locator("#dashboard-view")).to_be_visible()
        self.assertNoPageErrors()

    def test_choosing_a_report_is_remembered_over_the_dashboard(self):
        self.page.click("#dashboard-link")
        self.page.click('.report-link[data-slug="baseline"]')
        expect(self.page.locator("#report-view")).to_be_visible()

        self.goto("/")
        expect(self.page.locator("#report-view")).to_be_visible()
        expect(self.page.locator("#dashboard-view")).to_be_hidden()


def clear_cached_models(workspace):
    """Drop any view models the fixture workspace was copied in with.

    `normalize` writes into `tests/fixtures/workspace/cache` when it is run
    outside the harness, and those files are gitignored rather than deleted --
    so a machine that has run it has them and CI does not. A leftover model
    makes a report look already fetched, which is exactly what a refresh test
    must not start from.
    """
    for stale in (workspace / "cache").glob("*-view-model.json"):
        stale.unlink()


class RefreshAllReports(BrowserTest):
    """One button that brings every listed report up to date (#52).

    Refreshing was per-report only, so a few days away meant opening each report
    and clicking Refresh in turn. The sweep runs the real pipeline against
    `fake_github` -- fetch, normalize and build, per report -- rather than a
    stubbed route standing in for it, so what these assert is that the reports
    on disk actually changed.
    """

    PREBUILD_REPORTS = ("baseline",)

    @classmethod
    def prepare_workspace(cls):
        clear_cached_models(cls.workspace)

    def setUp(self):
        super().setUp()
        self.goto("/")

    def sub_lines(self):
        return self.page.locator(".report-link .sub").all_text_contents()

    def test_the_button_sits_under_the_heading_and_above_the_list(self):
        """Where #52 asked for it, and where it makes sense: it acts on the
        list, so it reads as belonging to the list."""
        sidebar = self.page.locator(".sidebar > *").evaluate_all(
            "els => els.map(e => e.id || e.textContent.trim())")
        self.assertEqual(sidebar[sidebar.index("Reports") + 1], "refresh-all")
        self.assertLess(sidebar.index("refresh-all"), sidebar.index("report-links"))

    def test_it_refreshes_every_report_in_the_list(self):
        expect(self.page.locator(".report-link")).to_have_count(FIXTURE_REPORTS)
        self.page.click("#refresh-all")

        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} reports updated")
        for sub in self.sub_lines():
            self.assertIn("just now", sub, "a report was left stale by the sweep")
        self.assertNoPageErrors()

    def test_every_report_is_written_to_the_cache_not_just_drawn(self):
        # Only 'baseline' is prebuilt, so a view model for each of the other
        # five is the evidence that the pipeline really ran per report.
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} reports updated")

        models = sorted(p.name for p in (self.workspace / "cache").glob("*-view-model.json"))
        expected = sorted(f"{p.stem}-view-model.json"
                          for p in (self.workspace / "definitions").glob("*.json"))
        self.assertEqual(models, expected)

    def test_the_button_goes_back_to_offering_the_sweep_afterwards(self):
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} reports updated")

        expect(self.page.locator("#refresh-all")).to_have_text("Refresh all")
        expect(self.page.locator("#refresh-all")).to_be_enabled()
        # The per-report button is disabled for the duration too, since the
        # server refreshes under one lock. It has to come back with it.
        expect(self.page.locator("#refresh")).to_be_enabled()

    def test_a_success_shows_and_then_clears_itself(self):
        """Nothing went wrong, so the note is an acknowledgement, not a record.

        Leaving it up turns it into furniture: it would still read "6 reports
        updated" tomorrow, describing a sweep nobody remembers running.
        """
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_be_visible()

        # Longer than NOTE_TIMEOUT_MS, since the clock starts when the sweep
        # ends rather than when the click happened.
        expect(self.page.locator("#sweep-note-summary")).not_to_be_visible(timeout=9000)

    def test_a_success_is_marked_with_the_tool_s_own_green_and_a_tick(self):
        """`--good` is the colour settings.html uses for a passing test.

        It is read off the computed style rather than compared to a hex
        literal, so this asserts "the shared token", not "this exact green" --
        retuning the palette should not fail a test about the sweep.
        """
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note.ok")).to_have_count(1)

        summary, good = self.page.evaluate("""() => {
          const el = document.getElementById('sweep-note-summary');
          return [getComputedStyle(el).color,
                  getComputedStyle(document.documentElement)
                    .getPropertyValue('--good').trim()];
        }""")
        self.assertNotEqual(good, "", "--good is not defined in this view")
        self.assertEqual(summary, self.page.evaluate(
            "c => { const d = document.createElement('div');"
            " d.style.color = c; document.body.appendChild(d);"
            " const v = getComputedStyle(d).color; d.remove(); return v; }", good))

        tick = self.page.evaluate(
            "getComputedStyle(document.getElementById('sweep-note-summary'),"
            " '::before').content")
        self.assertIn("✓", tick)

    def test_a_success_is_not_also_marked_as_an_error(self):
        # The two states are mutually exclusive, and both classes are toggled
        # on the same element, so a stale one would tint the wrong panel.
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note.ok")).to_have_count(1)
        expect(self.page.locator("#sweep-note.error")).to_have_count(0)

    def test_the_panel_opens_and_closes_on_a_transition(self):
        """Asserted as a declaration, not as a measurement.

        Sampling the height mid-flight is the obvious test and the flaky one:
        it fails on a loaded CI runner for reasons that have nothing to do with
        this page. Checking that the transition is declared catches what
        actually regresses, which is someone removing it.
        """
        declared = self.page.evaluate(
            "getComputedStyle(document.getElementById('sweep-note')).transitionProperty")
        self.assertIn("grid-template-rows", declared)

    def test_a_success_offers_no_dismiss_button(self):
        # It closes on its own, so a control to close it is one more thing on
        # screen that does not need to be there.
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_be_visible()
        expect(self.page.locator("#sweep-note-dismiss")).to_be_hidden()

    def test_it_works_from_the_dashboard_too(self):
        # The sweep belongs to the sidebar, which the dashboard shares. Only the
        # per-report controls are about a single report.
        self.page.click("#dashboard-link")
        expect(self.page.locator("#controls")).to_be_hidden()

        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} reports updated")
        expect(self.page.locator("#dashboard-view")).to_be_visible()
        self.assertNoPageErrors()


class RefreshAllRedrawsTheOpenReport(BrowserTest):
    """A class of its own, because it is about the state before the sweep.

    The workspace is shared across a class's tests, so a second test asserting
    on the fixture's timestamp would be asserting on whatever the first test
    left behind.
    """

    PREBUILD_REPORTS = ("baseline",)

    @classmethod
    def prepare_workspace(cls):
        clear_cached_models(cls.workspace)

    def test_the_chart_on_screen_is_redrawn_and_not_only_the_sidebar(self):
        # Otherwise the sweep updates the list underneath a chart still showing
        # the numbers it was drawn with.
        self.goto("/")
        self.page.click('.report-link[data-slug="baseline"]')
        expect(self.page.locator("#meta")).to_contain_text("15 Jun 2026")

        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} reports updated")
        expect(self.page.locator("#meta")).not_to_contain_text("15 Jun 2026")


class RefreshAllRespectsTheFilters(BrowserTest):
    """The sweep refreshes the list under it, not every report on disk.

    The sidebar shows one board at a time, and the button sits inside that list.
    Refreshing boards that are not on screen would spend a second account's rate
    limit on reports the reader cannot see, and the progress count would tick
    past reports that are not in the list it is counting.
    """

    PREBUILD_REPORTS = ("baseline",)

    prepare_workspace = ScopeFilters.__dict__["prepare_workspace"]

    def test_a_board_that_is_filtered_out_is_left_alone(self):
        self.goto("/")
        expect(self.page.locator("#scope-project")).to_have_value("acme-board")
        expect(self.page.locator(".report-link")).to_have_count(FIXTURE_REPORTS)

        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} reports updated")

        # beta-report is the one report on the other board, and it has never
        # been fetched -- so a model for it would mean the sweep reached it.
        self.assertFalse(
            (self.workspace / "cache" / "beta-report-view-model.json").exists(),
            "the sweep refreshed a report the sidebar was not listing")

    def test_switching_boards_drops_the_outcome_of_the_last_sweep(self):
        # The summary describes the list that was on screen, not the one
        # replacing it.
        self.goto("/")
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} reports updated")

        self.page.select_option("#scope-project", "beta-board")
        expect(self.page.locator("#sweep-note-summary")).not_to_be_visible()


class RefreshAllSurvivesAFailedReport(BrowserTest):
    """Failures must not stop the sweep, and must say why they happened.

    Two broken reports rather than one, because that is the shape the first bug
    report against this feature took: every report on one board failed at once,
    for a single cause outside the tool -- the organization had an IP allow list
    and the machine was not on it. The reports are independent, so stopping at
    the first failure would be the worst of both outcomes: some refreshed, no
    obvious sign of which.
    """

    @classmethod
    def prepare_workspace(cls):
        clear_cached_models(cls.workspace)
        # 'broken' and 'broken-too' sort between 'batch-day' and 'empty', so the
        # sweep hits them with reports on both sides -- the ones after are the
        # point. Both fail the same way, which is what the panel has to
        # summarise without repeating itself.
        definition = json.loads(
            (cls.workspace / "definitions" / "baseline.json").read_text())
        definition["additional_filter"] = fake_github.FAILING_QUALIFIER
        for slug, title in (("broken", "Broken Report"),
                            ("broken-too", "Broken Report Two")):
            (cls.workspace / "definitions" / f"{slug}.json").write_text(
                json.dumps({**definition, "copy": {"title": title}}))

    def setUp(self):
        super().setUp()
        self.goto("/")

    def test_the_reports_after_the_failure_are_still_refreshed(self):
        expect(self.page.locator(".report-link")).to_have_count(FIXTURE_REPORTS + 2)
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} updated, 2 failed")

        for slug in ("baseline", "empty", "overflow"):
            self.assertTrue(
                (self.workspace / "cache" / f"{slug}-view-model.json").exists(),
                f"{slug} was left stale by a failure earlier in the sweep")

    def test_the_panel_names_the_reason_and_not_only_the_count(self):
        """The count alone is what made a working feature look broken.

        "0 updated, 5 failed" names neither the cause nor the fix. The message
        that named both was on a title attribute, which nobody hovers.
        """
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note.error")).to_have_count(1)
        expect(self.page.locator("#sweep-note-detail")).to_have_text(
            "Simulated API failure.")

    def test_one_cause_shared_by_several_reports_is_stated_once(self):
        # Two reports, one reason. Repeating it per report would bury the fix
        # in a list, which is exactly what it is not.
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} updated, 2 failed")
        self.assertEqual(
            self.page.locator("#sweep-note-detail").text_content(),
            "Simulated API failure.")

    def test_the_per_report_breakdown_is_still_available(self):
        # Deduplicated in the panel, in full on the title, for the case where
        # the reports genuinely failed for different reasons.
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note")).to_have_attribute(
            "title",
            "broken: Simulated API failure.\nbroken-too: Simulated API failure.")

    def test_a_failure_gets_neither_the_green_nor_the_tick(self):
        """The inverse of the success case: the two must differ at a glance.

        Both classes are toggled on the same element, so a stale `ok` would put
        a green tick on a panel reporting five failures.
        """
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note.error")).to_have_count(1)
        expect(self.page.locator("#sweep-note.ok")).to_have_count(0)

        tick = self.page.evaluate(
            "getComputedStyle(document.getElementById('sweep-note-summary'),"
            " '::before').content")
        self.assertNotIn("✓", tick)

    def test_a_failure_stays_put_rather_than_timing_out(self):
        """A sweep can take a minute, and the reader may not be watching.

        A message that fades is a message nobody read, which is how this
        feature's first real failure went unexplained.
        """
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-detail")).to_be_visible()

        self.page.wait_for_timeout(7000)   # comfortably past the success timeout
        expect(self.page.locator("#sweep-note-detail")).to_be_visible()

    def test_a_failure_can_be_dismissed(self):
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-dismiss")).to_be_visible()

        self.page.click("#sweep-note-dismiss")
        expect(self.page.locator("#sweep-note-detail")).not_to_be_visible()
        self.assertNoPageErrors()

    def test_the_report_that_failed_still_says_it_has_no_data(self):
        self.page.click("#refresh-all")
        expect(self.page.locator("#sweep-note-summary")).to_have_text(
            f"{FIXTURE_REPORTS} updated, 2 failed")
        expect(self.page.locator('.report-link[data-slug="broken"] .sub')
               ).to_have_text("not fetched")
        self.assertNoPageErrors()


class FooterNamesTheRightBoard(BrowserTest):
    """The footer used to name one particular board, hardcoded.

    It named its author's own internal board for every reader of every report --
    wrong for anyone but them, and it carried that name into published pages and
    into any HTML shared from here.
    """

    PREBUILD_REPORTS = ("baseline",)

    def test_it_names_the_board_the_report_came_from(self):
        self.goto("/")
        expect(self.page.locator("#footer")).to_have_text(
            "Acme Delivery · ticket_aging.py")

    def test_it_falls_back_to_the_tool_when_there_is_no_board_yet(self):
        # A report that has never been fetched has no board title to show.
        self.goto("/")
        self.page.click('.report-link[data-slug="batch-day"]')
        expect(self.page.locator("#footer")).to_have_text("ticket_aging.py")

    def test_no_board_name_is_baked_into_the_page(self):
        # The two fragments of that board's name are spelled out here on
        # purpose, and this is the only place in the repository that should
        # carry them: asserting a particular name never reaches the page is not
        # something you can do without naming it. Leave them.
        self.goto("/")
        html = self.page.content()
        for leaked in ("nyulh", "ContentHub"):
            self.assertNotIn(leaked, html,
                             "an internal board name reached the rendered page")


if __name__ == "__main__":
    unittest.main()
