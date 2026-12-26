"""Mocked tests: no network, no token. A fake opener serves canned GitHub JSON."""
import json
import os
import sys
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from pr_radar.cli import main  # noqa: E402
from pr_radar.core import (  # noqa: E402
    GitHubClient,
    GitHubError,
    build_report,
    repo_from_url,
    review_summary,
)
from pr_radar.render import render_json, render_markdown, render_table  # noqa: E402

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)

OPEN_ITEMS = [
    {
        "number": 93,
        "title": "fix: zero width control runes",
        "html_url": "https://github.com/huandu/xstrings/pull/93",
        "repository_url": "https://api.github.com/repos/huandu/xstrings",
        "draft": False,
        "comments": 2,
        "created_at": "2026-12-20T12:00:00Z",
        "updated_at": "2026-12-25T12:00:00Z",  # stale 1d
    },
    {
        "number": 10,
        "title": "Fix separatorcase | trailing",
        "html_url": "https://github.com/dmlls/python-casefy/pull/10",
        "repository_url": "https://api.github.com/repos/dmlls/python-casefy",
        "draft": False,
        "comments": 0,
        "created_at": "2026-11-26T12:00:00Z",
        "updated_at": "2026-12-01T12:00:00Z",  # stale 25d
    },
    {
        "number": 328,
        "title": "fix: return error instead of panicking",
        "html_url": "https://github.com/darccio/mergo/pull/328",
        "repository_url": "https://api.github.com/repos/darccio/mergo",
        "draft": True,
        "comments": 5,
        "created_at": "2026-12-24T12:00:00Z",
        "updated_at": "2026-12-26T12:00:00Z",  # stale 0d
    },
]

REVIEWS = {
    ("huandu/xstrings", 93): [
        {"user": {"login": "huandu"}, "state": "APPROVED"},
    ],
    ("dmlls/python-casefy", 10): [
        {"user": {"login": "dmlls"}, "state": "CHANGES_REQUESTED"},
        {"user": {"login": "dmlls"}, "state": "COMMENTED"},
    ],
    ("darccio/mergo", 328): [
        {"user": {"login": "darccio"}, "state": "CHANGES_REQUESTED"},
        {"user": {"login": "darccio"}, "state": "APPROVED"},  # latest wins
        {"user": {"login": "jenam977-dot"}, "state": "APPROVED"},  # self ignored
    ],
}


def make_opener(calls=None, fail_status=None):
    def opener(url, headers, timeout):
        if calls is not None:
            calls.append((url, dict(headers)))
        if fail_status:
            return fail_status, b'{"message":"nope"}'
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if parsed.path == "/search/issues":
            q = query["q"][0]
            if "is:merged" in q:
                return 200, json.dumps({"total_count": 32, "items": []}).encode()
            return 200, json.dumps({"total_count": len(OPEN_ITEMS), "items": OPEN_ITEMS}).encode()
        if parsed.path.endswith("/reviews"):
            parts = parsed.path.split("/")  # ['', 'repos', owner, repo, 'pulls', n, 'reviews']
            key = (f"{parts[2]}/{parts[3]}", int(parts[5]))
            return 200, json.dumps(REVIEWS.get(key, [])).encode()
        return 404, b"{}"

    return opener


def make_client(**kwargs):
    kwargs.setdefault("token", "")  # explicitly no token unless a test sets one
    return GitHubClient(opener=make_opener(**kwargs.pop("opener_kwargs", {})), **kwargs)


def test_report_counts_and_classification():
    report = build_report(make_client(), "jenam977-dot", now=NOW)
    assert report.open_count == 3
    assert report.merged_count == 32
    assert report.approved_count == 2
    assert report.changes_requested_count == 1
    assert report.stale_count == 1  # only casefy, 25d >= 14d
    # Urgent first: changes requested leads.
    assert report.pull_requests[0].ref == "dmlls/python-casefy#10"
    assert report.pull_requests[0].stale_days == 25
    assert report.pull_requests[0].age_days == 30
    by_ref = {p.ref: p for p in report.pull_requests}
    assert by_ref["huandu/xstrings#93"].review_status == "approved"
    assert by_ref["darccio/mergo#328"].review_status == "approved"  # latest review wins
    assert by_ref["darccio/mergo#328"].approvals == 1  # self-approval ignored
    assert by_ref["darccio/mergo#328"].draft is True


def test_no_reviews_skips_review_calls():
    calls = []
    client = GitHubClient(token="", opener=make_opener(calls=calls))
    report = build_report(client, "jenam977-dot", fetch_reviews=False, now=NOW)
    assert all(p.review_status == "unknown" for p in report.pull_requests)
    assert not any("/reviews" in url for url, _ in calls)


def test_token_sent_but_never_printed(capsys=None):
    calls = []
    client = GitHubClient(token="secret-token-123", opener=make_opener(calls=calls))
    report = build_report(client, "jenam977-dot", now=NOW)
    assert any(h.get("Authorization") == "Bearer secret-token-123" for _, h in calls)
    for rendered in (render_table(report), render_markdown(report), render_json(report)):
        assert "secret-token-123" not in rendered


def test_no_token_no_auth_header():
    calls = []
    client = GitHubClient(token="", opener=make_opener(calls=calls))
    build_report(client, "jenam977-dot", now=NOW)
    assert all("Authorization" not in h for _, h in calls)
    assert client.authenticated is False


def test_rate_limit_and_auth_errors():
    for status, needle in ((403, "rate limit"), (401, "token"), (404, "not found")):
        client = GitHubClient(token="", opener=make_opener(fail_status=status))
        try:
            build_report(client, "jenam977-dot", now=NOW)
        except GitHubError as exc:
            assert needle in str(exc)
            assert exc.status == status
        else:
            raise AssertionError(f"expected GitHubError for {status}")


def test_review_summary_dismissed_and_commented():
    reviews = [
        {"user": {"login": "a"}, "state": "CHANGES_REQUESTED"},
        {"user": {"login": "a"}, "state": "DISMISSED"},
        {"user": {"login": "b"}, "state": "COMMENTED"},
    ]
    status, approvals, changes = review_summary(reviews, "author")
    assert (status, approvals, changes) == ("review_required", 0, 0)


def test_renderers():
    report = build_report(make_client(), "jenam977-dot", now=NOW)
    table = render_table(report)
    assert "3 open" in table and "32 merged" in table and "CHANGES" in table
    md = render_markdown(report)
    assert "[huandu/xstrings#93](https://github.com/huandu/xstrings/pull/93)" in md
    assert "separatorcase \\| trailing" in md  # pipe escaped
    data = json.loads(render_json(report))
    assert data["merged_count"] == 32
    assert data["pull_requests"][0]["review_status"] == "changes_requested"


def test_repo_from_url():
    assert repo_from_url("https://api.github.com/repos/owner/name") == "owner/name"


def test_cli_exit_codes(capsys=None):
    client = make_client()
    assert main(["jenam977-dot", "--format", "json"], client=client) == 0
    # Changes requested exists -> --fail-on-changes exits 1.
    assert main(["jenam977-dot", "--fail-on-changes"], client=make_client()) == 1
    # API failure -> exit 2.
    bad = GitHubClient(token="", opener=make_opener(fail_status=403))
    assert main(["jenam977-dot"], client=bad) == 2
