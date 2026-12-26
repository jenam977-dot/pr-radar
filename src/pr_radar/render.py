"""Render a RadarReport as table, Markdown, or JSON."""
from __future__ import annotations

import json

from .core import RadarReport

_STATUS_LABEL = {
    "approved": "APPROVED",
    "changes_requested": "CHANGES",
    "review_required": "waiting",
    "unknown": "?",
}


def _summary_line(report: RadarReport) -> str:
    return (
        f"@{report.username}: {report.open_count} open, "
        f"{report.merged_count} merged, "
        f"{report.approved_count} approved, "
        f"{report.changes_requested_count} changes requested, "
        f"{report.stale_count} stale (>={report.stale_threshold_days}d)"
    )


def render_table(report: RadarReport) -> str:
    lines = [_summary_line(report), ""]
    if not report.pull_requests:
        lines.append("No open pull requests.")
        return "\n".join(lines)
    header = ("STATUS", "PR", "STALE", "AGE", "TITLE")
    rows = [
        (
            _STATUS_LABEL.get(pr.review_status, pr.review_status),
            pr.ref,
            f"{pr.stale_days}d",
            f"{pr.age_days}d",
            (pr.title[:60] + (" [draft]" if pr.draft else "")),
        )
        for pr in report.pull_requests
    ]
    widths = [max(len(header[i]), *(len(r[i]) for r in rows)) for i in range(len(header))]
    lines.append("  ".join(header[i].ljust(widths[i]) for i in range(len(header))))
    lines.append("  ".join("-" * widths[i] for i in range(len(header))))
    for row in rows:
        lines.append("  ".join(row[i].ljust(widths[i]) for i in range(len(header))))
    return "\n".join(lines)


def render_markdown(report: RadarReport) -> str:
    lines = [
        f"# PR Radar — @{report.username}",
        "",
        f"- Open: **{report.open_count}**",
        f"- Merged (all time): **{report.merged_count}**",
        f"- Approved, waiting on merge: **{report.approved_count}**",
        f"- Changes requested: **{report.changes_requested_count}**",
        f"- Stale (>={report.stale_threshold_days} days, no update): **{report.stale_count}**",
        "",
    ]
    if not report.pull_requests:
        lines.append("No open pull requests.")
        return "\n".join(lines)
    lines += [
        "| Status | PR | Stale | Age | Title |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for pr in report.pull_requests:
        title = pr.title.replace("|", "\\|") + (" [draft]" if pr.draft else "")
        lines.append(
            f"| {_STATUS_LABEL.get(pr.review_status, pr.review_status)} "
            f"| [{pr.ref}]({pr.url}) | {pr.stale_days}d | {pr.age_days}d | {title} |"
        )
    return "\n".join(lines)


def render_json(report: RadarReport) -> str:
    return json.dumps(report.to_dict(), indent=2)


RENDERERS = {"table": render_table, "markdown": render_markdown, "json": render_json}
