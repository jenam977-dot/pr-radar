# PR Radar

[![CI](https://github.com/jenam977-dot/pr-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/jenam977-dot/pr-radar/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/github-pr-radar.svg)](https://pypi.org/project/github-pr-radar/)

See all your open GitHub pull requests in one place — which are **approved**
and waiting on merge, which have **changes requested**, which have gone
**stale**, and how many you have **merged** in total.

Built for contributors with PRs spread across many repositories, where
GitHub's own list never tells you what needs your attention first.

- **No token needed** — uses the public GitHub API. Set `GITHUB_TOKEN`
  (optional) to raise rate limits.
- **Zero dependencies**, Python ≥ 3.10.
- Output as a **table**, **Markdown**, or **JSON** (for scripts and CI).
- Most urgent first: changes requested, then approved, then the stalest.

## Install

```bash
pip install github-pr-radar
# or without a permanent install: pipx run github-pr-radar
```

The PyPI package is `github-pr-radar` (the `pr-radar` name on PyPI
belongs to an unrelated project); the command is `pr-radar`.

## Usage

```bash
pr-radar jenam977-dot
```

```text
@jenam977-dot: 152 open, 32 merged, 4 approved, 1 changes requested, 61 stale (>=14d)

STATUS    PR                          STALE  AGE  TITLE
--------  --------------------------  -----  ---  ----------------------------------------
CHANGES   dmlls/python-casefy#10      25d    30d  Fix separatorcase trailing separator
APPROVED  darccio/mergo#328           0d     2d   fix: return error instead of panicking
APPROVED  huandu/xstrings#93          1d     6d   fix: zero width control runes
waiting   lifeomic/attempt#87         9d     21d  fix: retry backoff jitter
```

Options:

```bash
pr-radar <username> --format markdown   # paste into an issue or notes
pr-radar <username> --format json       # machine-readable
pr-radar <username> --stale-days 7      # stale threshold (default 14)
pr-radar <username> --limit 200         # max open PRs to list (default 100)
pr-radar <username> --no-reviews        # skip review lookups (faster)
pr-radar <username> --fail-on-changes   # exit 1 if changes are requested (CI)
```

The username can also come from the `GITHUB_USERNAME` environment variable.

## How it works

1. GitHub Search API finds your open PRs (`type:pr author:<you> is:open`)
   and your merged count (`is:merged`).
2. For each open PR it reads the reviews; the latest decisive review per
   reviewer wins (approved / changes requested / dismissed).
3. Stale days = days since the PR was last updated.

Unauthenticated, GitHub allows 60 requests/hour and each PR costs one
review lookup, so with many open PRs either set `GITHUB_TOKEN` (5,000/hour)
or use `--no-reviews`. The token is only sent to `api.github.com` and is
never printed.

## Companion tools

- [llm-gateway-doctor](https://github.com/jenam977-dot/llm-gateway-doctor) —
  health-check CLI for OpenAI-compatible LLM gateways.
- [free-api-doctor](https://github.com/jenam977-dot/free-api-doctor) —
  check which of your free AI API providers actually work right now.

## Contributing

Issues and pull requests welcome. Good first contributions: a new check/rule with a test, a provider preset, or a docs fix. Run the test suite before opening a PR (see Develop above, where present).

## License

MIT — see [LICENSE](LICENSE).
