"""A stand-in for `github.graphql`, so browser tests never touch the network.

#28 called this out as the reason browser tests are affordable here: every
network call in the tool goes through one function, so there is no HTTP mock
server to run and no request interception to configure. Replacing that one name
takes the whole tool offline.

**Install this before importing the tool.** Every module does
`from github import graphql`, which copies the reference into its own namespace
at import time. Patching `github.graphql` afterwards rebinds the original module
attribute and nothing else — the already-imported copies keep calling the real
one, and the first test to hit a form would open a socket. `serve_stub.py`
patches first and imports second for exactly this reason.

The canned board matches `tests/fixtures/workspace/projects.json`, so what the
forms show lines up with what is on disk.
"""
import json
import re

# Matches the fixture workspace's board, so the settings page and the report
# definitions describe the same thing.
BOARD_TITLE = "Acme Delivery"
BOARD_STATUSES = ["Todo/Ready", "In Progress", "Dev Done / Peer Review",
                  "PR Validated", "Ready for QA", "Done"]
REPOSITORIES = ["acme/web", "acme/api"]
VIEWER_LOGIN = "acme-bot"

# The issues the fake board holds, returned by every report's item query. Two is
# enough: what the refresh tests check is that the pipeline ran and what the page
# did with the result. The arithmetic on top of it belongs to the golden-file
# tests, which read fixtures rather than this.
BOARD_ISSUES = [
    {"id": "I_fake501", "number": 501, "title": "Fake issue one",
     "url": "https://github.com/acme/web/issues/501",
     "repository": {"nameWithOwner": "acme/web"}},
    {"id": "I_fake502", "number": 502, "title": "Fake issue two",
     "url": "https://github.com/acme/api/issues/502",
     "repository": {"nameWithOwner": "acme/api"}},
]

# When the fake issues entered the column being measured. Fixed rather than
# relative to now, so an age never depends on how long the suite took to run.
ENTERED_AT = "2026-05-04T09:00:00Z"

# A test hook, not a GitHub qualifier: a report whose filter contains this gets
# an API error instead of data. Nothing else in a definition reaches this fake
# in a form a failure could be keyed off -- the slug never appears in a query --
# and "one report failing does not leave the rest stale" is worth a test.
FAILING_QUALIFIER = "simulate:api-error"

# The board and column the last item query named, so the timelines handed to
# the call after it put these issues in that column, on that board.
#
# The timeline query names only node ids -- it has no idea which report is being
# built, and normalize matches events on both board number and status -- so both
# have to be carried across the two calls. One slot is enough because a refresh
# fetches items and then their histories, for one report at a time, under the
# server's refresh lock. Without this the fake would answer every report with
# issues that never entered its column, and every refresh would come back empty.
pending = {"board": None, "status": None}

# Every query this stub was asked, so a test can assert that a button which
# should not have called GitHub did not, and that one which should did.
calls = []


def api_error(message):
    """Fail the way the real seam fails, so the tool's own error path runs.

    `GitHubError` is imported here rather than at the top of the file on
    purpose. `github` pulls in `accounts`, which pulls in `workspace`, and
    `workspace` fixes its paths from `GH_INSIGHTS_HOME` the first time it is
    imported. A module-level import would therefore point any process that
    merely *imports this file* -- a test module reading a constant out of it,
    say -- at the developer's own workspace, before `tests/helpers` has had a
    chance to redirect it. That failure shows up in unrelated tests.
    """
    from github import GitHubError
    raise GitHubError(message)


def graphql(query, account=None):
    """Answer the handful of query shapes the server actually sends.

    Deliberately matched on substrings rather than parsed: the point is to
    return plausible data for a known caller, not to reimplement GraphQL. An
    unrecognised query raises rather than returning an empty dict, because a
    silently empty answer would show up as a confusing assertion failure three
    layers away instead of naming the query nobody taught this about.
    """
    calls.append({"query": query, "account": account})

    if "viewer" in query and "rateLimit" in query:
        return {"viewer": {"login": VIEWER_LOGIN},
                "rateLimit": {"remaining": 4987}}

    ids = re.search(r"nodes\(ids:\s*\[(.*?)\]", query)
    if ids:
        # Stage 1's second half: status timelines for the issues the item query
        # just returned, each moved into the column that query filtered on.
        return {"nodes": [timeline_for(node_id)
                          for node_id in re.findall(r'"([^"]+)"', ids.group(1))]}

    scope = "user" if re.search(r"\buser\(login:", query) else "organization"

    if "projectsV2(" in query:
        # The board picker. Returns a couple of hits so a test can click one.
        return {scope: {"projectsV2": {
            "totalCount": 2,
            "nodes": [
                {"number": 1, "title": BOARD_TITLE, "closed": False},
                {"number": 7, "title": "Acme Platform", "closed": False},
            ],
        }}}

    # A report's own item query, which is the first call of every refresh. It
    # has to be matched *before* the preview branch below, whose shape it also
    # satisfies: both ask `projectV2 { items(query:) }`. `pageInfo` is the
    # difference -- only the paging loop asks for it -- and answering this one
    # from the preview branch returns items with no ids and no page info, which
    # surfaces as a KeyError from inside the pipeline rather than as a missing
    # answer here.
    if "pageInfo" in query and "items(" in query:
        number = int(re.search(r"projectV2\(number:\s*(\d+)", query).group(1))
        if number not in (1, 7):
            return {scope: {"projectV2": None}}

        # Greedy to the last quote, as below: the composed filter carries
        # escaped quotes of its own. Only the column name is wanted, and a
        # report naming a column this board does not have matches nothing --
        # which is the same answer GitHub would give.
        wanted = re.search(r'query:\s*"(.*)"\s*\)', query)
        composed = wanted.group(1) if wanted else ""
        if FAILING_QUALIFIER in composed:
            api_error("Simulated API failure.")

        pending["board"] = number
        pending["status"] = next((s for s in BOARD_STATUSES if s in composed), None)

        nodes = [] if pending["status"] is None else BOARD_ISSUES
        return {scope: {"projectV2": {
            "number": number,
            "title": BOARD_TITLE if number == 1 else "Acme Platform",
            # Ids as well as names: the pipeline records these so a later rename
            # can be recognised as one. Stable per name, as GitHub's are.
            "field": {"options": [{"id": f"opt-{s.lower().replace(' ', '-')}", "name": s}
                                  for s in BOARD_STATUSES]},
            "items": {
                "totalCount": len(nodes),
                "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": [{"content": issue} for issue in nodes],
            },
        }}}

    # Must require `query:` as well: `inspect_board` also asks for `items`, as
    # `items(first: 1) { totalCount }`, and answering that one from here returns
    # a board with no title or Status field -- which the server then raises a
    # KeyError on. The symptom is a settings page that never shows a result and
    # a test that times out pointing at the button rather than at this.
    if "items(" in query and "query:" in query and "projectV2(" in query:
        # The report form's filter preview. Answers with a couple of issues so
        # the form can report a match; a filter naming a status the fixture
        # board does not have returns nothing, which is the case the preview
        # exists to catch.
        # Greedy to the last quote: the composed filter contains escaped
        # quotes of its own, so a non-greedy match stops inside it.
        wanted = re.search(r'query:\s*"(.*)"\s*\)', query)
        composed = wanted.group(1) if wanted else ""
        # The composed filter arrives with its quotes escaped for GraphQL, so
        # match on the status name itself rather than trying to reproduce the
        # quoting -- the question is only whether this board has that column.
        known = any(s in composed for s in BOARD_STATUSES)
        if not known:
            return {scope: {"projectV2": {"items": {"totalCount": 0, "nodes": []}}}}
        return {scope: {"projectV2": {"items": {
            "totalCount": 2,
            "nodes": [
                {"content": {"number": 105, "title": "Fixture issue one"}},
                {"content": {"number": 203, "title": "Fixture issue two"}},
            ],
        }}}}

    if "projectV2(" in query:
        number = int(re.search(r"projectV2\(number:\s*(\d+)", query).group(1))
        # Only the fixture board exists; anything else is a typo in the form,
        # which is a case the settings page is supposed to report.
        if number not in (1, 7):
            return {scope: {"projectV2": None}}
        return {scope: {"projectV2": {
            "title": BOARD_TITLE if number == 1 else "Acme Platform",
            "items": {"totalCount": 42},
            "repositories": {"nodes": [{"nameWithOwner": r} for r in REPOSITORIES]},
            "field": {"options": [{"name": s} for s in BOARD_STATUSES]},
        }}}

    raise AssertionError(
        "fake_github has no answer for this query. Add one rather than "
        "letting a test reach the network:\n" + query.strip()[:400]
    )


def timeline_for(node_id):
    """One fake issue, with a single move into the column being measured.

    A null entry means an id that no longer resolves, which the pipeline is
    expected to survive; an id this fake never handed out gets that treatment.
    """
    issue = next((i for i in BOARD_ISSUES if i["id"] == node_id), None)
    if issue is None:
        return None
    return {**issue, "timelineItems": {
        "totalCount": 1,
        "nodes": [{
            "createdAt": ENTERED_AT,
            "previousStatus": "Todo/Ready",
            "status": pending["status"],
            "actor": {"login": VIEWER_LOGIN},
            "project": {"number": pending["board"], "title": BOARD_TITLE},
        }],
    }}


def install():
    """Replace the real network seam and the credential lookup.

    `resolve_token` shells out to `gh`, so leaving it alone would make the
    tests depend on whether the machine running them happens to be logged in --
    passing on a laptop and failing in CI, or worse, the reverse.
    """
    import github
    github.graphql = graphql

    import accounts
    accounts.resolve_token = lambda account=None: "fake-token-for-tests"


def dump_calls(path):
    """Write the recorded calls where the parent process can read them."""
    with open(path, "w") as handle:
        json.dump(calls, handle)
