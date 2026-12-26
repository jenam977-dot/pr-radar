"""PR Radar core: fetch and classify a user's GitHub pull requests.

Zero dependencies. Uses the public GitHub REST API; a token is optional
(``GITHUB_TOKEN`` env var) and only raises rate limits / unlocks private
repos. The token is never printed.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

API_BASE = "https://api.github.com"
USER_AGENT = "pr-radar/0.1.0 (+https://github.com/jenam977-dot/pr-radar)"


class GitHubError(Exception):
    """Raised when the GitHub API cannot be used (network, auth, rate limit)."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class PullRequest:
    repo: str  # "owner/name"
    number: int
    title: str
    url: str
    state: str  # "open" (merged PRs are only counted, not listed)
    draft: bool
    created_at: str
    updated_at: str
    age_days: int
    stale_days: int  # days since last update
    review_status: str = "unknown"  # approved | changes_requested | review_required | unknown
    approvals: int = 0
    changes_requested: int = 0
    comments: int = 0

    @property
    def ref(self) -> str:
        return f"{self.repo}#{self.number}"


@dataclass
class RadarReport:
    username: str
    generated_at: str
    open_count: int
    merged_count: int
    approved_count: int = 0
    changes_requested_count: int = 0
    stale_count: int = 0  # open PRs with no update for >= stale_threshold days
    stale_threshold_days: int = 14
    pull_requests: list[PullRequest] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = asdict(self)
        return data


# --------------------------------------------------------------------------
# HTTP layer (injectable for tests)
# --------------------------------------------------------------------------

def _default_opener(url: str, headers: dict, timeout: float):
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.read()


class GitHubClient:
    def __init__(
        self,
        token: str | None = None,
        timeout: float = 15.0,
        opener=None,
        api_base: str = API_BASE,
    ):
        # Token from argument or env; never stored in output, never printed.
        self._token = token if token is not None else os.environ.get("GITHUB_TOKEN") or None
        self.timeout = timeout
        self._opener = opener or _default_opener
        self.api_base = api_base.rstrip("/")

    @property
    def authenticated(self) -> bool:
        return bool(self._token)

    def get_json(self, path: str, params: dict | None = None):
        url = f"{self.api_base}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            status, body = self._opener(url, headers, self.timeout)
        except urllib.error.HTTPError as exc:
            status, body = exc.code, exc.read() if hasattr(exc, "read") else b""
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise GitHubError(f"network error talking to GitHub: {exc}") from exc

        if status == 401:
            raise GitHubError("GitHub rejected the token (401). Check GITHUB_TOKEN.", 401)
        if status == 403:
            raise GitHubError(
                "GitHub rate limit hit (403). Set GITHUB_TOKEN to raise the limit, "
                "or wait and retry.",
                403,
            )
        if status == 404:
            raise GitHubError("not found on GitHub (404). Check the username.", 404)
        if status >= 400:
            raise GitHubError(f"GitHub API error (HTTP {status}).", status)
        try:
            return json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise GitHubError("GitHub returned invalid JSON.") from exc

    # -- search ------------------------------------------------------------

    def search_count(self, query: str) -> int:
        data = self.get_json("/search/issues", {"q": query, "per_page": 1})
        return int(data.get("total_count", 0))

    def search_open_prs(self, username: str, limit: int = 100) -> list[dict]:
        items: list[dict] = []
        page = 1
        while len(items) < limit:
            per_page = min(100, limit - len(items))
            data = self.get_json(
                "/search/issues",
                {
                    "q": f"type:pr author:{username} is:open",
                    "per_page": per_page,
                    "page": page,
                    "sort": "updated",
                    "order": "desc",
                },
            )
            batch = data.get("items", [])
            items.extend(batch)
            if len(batch) < per_page:
                break
            page += 1
        return items[:limit]

    def pr_reviews(self, repo: str, number: int) -> list[dict]:
        data = self.get_json(f"/repos/{repo}/pulls/{number}/reviews", {"per_page": 100})
        return data if isinstance(data, list) else []


# --------------------------------------------------------------------------
# Classification
# --------------------------------------------------------------------------

def parse_time(value: str) -> datetime:
    # GitHub timestamps: 2026-12-26T10:00:00Z
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def days_between(earlier: datetime, later: datetime) -> int:
    return max(0, (later - earlier).days)


def repo_from_url(repository_url: str) -> str:
    """https://api.github.com/repos/owner/name -> owner/name"""
    marker = "/repos/"
    if marker in repository_url:
        return repository_url.split(marker, 1)[1].strip("/")
    return repository_url


def review_summary(reviews: list[dict], author: str) -> tuple[str, int, int]:
    """Latest decisive review per reviewer wins.

    Returns (status, approvals, changes_requested) where status is
    approved | changes_requested | review_required.
    """
    latest: dict[str, str] = {}
    for review in reviews:
        user = (review.get("user") or {}).get("login", "")
        state = (review.get("state") or "").upper()
        if not user or user.lower() == author.lower():
            continue
        if state in ("APPROVED", "CHANGES_REQUESTED"):
            latest[user] = state
        elif state == "DISMISSED":
            latest.pop(user, None)
        # COMMENTED / PENDING do not change the decisive state.
    approvals = sum(1 for s in latest.values() if s == "APPROVED")
    changes = sum(1 for s in latest.values() if s == "CHANGES_REQUESTED")
    if changes:
        status = "changes_requested"
    elif approvals:
        status = "approved"
    else:
        status = "review_required"
    return status, approvals, changes


def build_report(
    client: GitHubClient,
    username: str,
    *,
    limit: int = 100,
    fetch_reviews: bool = True,
    stale_threshold_days: int = 14,
    now: datetime | None = None,
) -> RadarReport:
    now = now or datetime.now(timezone.utc)
    merged_count = client.search_count(f"type:pr author:{username} is:merged")
    open_items = client.search_open_prs(username, limit=limit)

    prs: list[PullRequest] = []
    for item in open_items:
        repo = repo_from_url(item.get("repository_url", ""))
        created = parse_time(item["created_at"])
        updated = parse_time(item["updated_at"])
        pr = PullRequest(
            repo=repo,
            number=int(item["number"]),
            title=item.get("title", ""),
            url=item.get("html_url", ""),
            state="open",
            draft=bool(item.get("draft", False)),
            created_at=item["created_at"],
            updated_at=item["updated_at"],
            age_days=days_between(created, now),
            stale_days=days_between(updated, now),
            comments=int(item.get("comments", 0)),
        )
        if fetch_reviews:
            try:
                reviews = client.pr_reviews(repo, pr.number)
            except GitHubError:
                reviews = []
                pr.review_status = "unknown"
            else:
                status, approvals, changes = review_summary(reviews, username)
                pr.review_status = status
                pr.approvals = approvals
                pr.changes_requested = changes
        prs.append(pr)

    # Most urgent first: changes requested, then approved (waiting on merge),
    # then the stalest.
    rank = {"changes_requested": 0, "approved": 1, "review_required": 2, "unknown": 3}
    prs.sort(key=lambda p: (rank.get(p.review_status, 3), -p.stale_days))

    return RadarReport(
        username=username,
        generated_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        open_count=len(prs),
        merged_count=merged_count,
        approved_count=sum(1 for p in prs if p.review_status == "approved"),
        changes_requested_count=sum(1 for p in prs if p.review_status == "changes_requested"),
        stale_count=sum(1 for p in prs if p.stale_days >= stale_threshold_days),
        stale_threshold_days=stale_threshold_days,
        pull_requests=prs,
    )
