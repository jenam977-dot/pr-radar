"""PR Radar command-line interface."""
from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .core import GitHubClient, GitHubError, build_report
from .render import RENDERERS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-radar",
        description=(
            "See all your open GitHub PRs in one place: approved, "
            "changes requested, stale, and your merged count. "
            "No token needed; set GITHUB_TOKEN to raise rate limits."
        ),
    )
    parser.add_argument("username", nargs="?", help="GitHub username, e.g. jenam977-dot")
    parser.add_argument(
        "--format",
        choices=sorted(RENDERERS),
        default="table",
        help="output format (default: table)",
    )
    parser.add_argument("--limit", type=int, default=100, help="max open PRs to list (default: 100)")
    parser.add_argument(
        "--stale-days",
        type=int,
        default=14,
        help="days without an update before a PR counts as stale (default: 14)",
    )
    parser.add_argument(
        "--no-reviews",
        action="store_true",
        help="skip per-PR review lookups (faster, avoids rate limits)",
    )
    parser.add_argument(
        "--fail-on-changes",
        action="store_true",
        help="exit 1 if any open PR has changes requested (CI-friendly)",
    )
    parser.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout seconds")
    parser.add_argument("--version", action="version", version=f"pr-radar {__version__}")
    return parser


def main(argv: list[str] | None = None, client: GitHubClient | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    username = args.username or os.environ.get("GITHUB_USERNAME")
    if not username:
        parser.error("username is required (or set GITHUB_USERNAME)")
    if args.limit < 1:
        parser.error("--limit must be >= 1")

    client = client or GitHubClient(timeout=args.timeout)
    try:
        report = build_report(
            client,
            username,
            limit=args.limit,
            fetch_reviews=not args.no_reviews,
            stale_threshold_days=args.stale_days,
        )
    except GitHubError as exc:
        print(f"pr-radar: {exc}", file=sys.stderr)
        return 2

    print(RENDERERS[args.format](report))
    if args.fail_on_changes and report.changes_requested_count:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
