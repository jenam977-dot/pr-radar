# Security Policy

## Reporting a vulnerability

Please do not open a public issue for security problems. Use GitHub's
private vulnerability reporting for this repository
(Security tab → Report a vulnerability), or email manas@manasonroads.cv.

Include: affected version, exact command, Python version, and error output
with all API keys, tokens and secrets removed. Never paste a real key.

## Supported versions

Only the latest release is supported. Fixes ship as a new patch release
on PyPI and GitHub Releases.

## Scope notes

This tool runs locally and talks only to endpoints you configure.
API keys are read from environment variables or files you name and are
never printed in output.
