"""Check pull requests and commit messages for forbidden trailers and bot banners.

Used both locally (via `check-message <path>`) and by the reusable
`.github/workflows/commit-hygiene.yml` workflow (`check-pr`).

PR titles, bodies, and commit messages are read exclusively from the GitHub API
or local files — never interpolated into a shell command.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

FORBIDDEN_TRAILER_RE = re.compile(r"(?i)^[ \t]*co-authored-by:[ \t]*.*$")
FORBIDDEN_LINE_PATTERNS: tuple[re.Pattern[str], ...] = (
    FORBIDDEN_TRAILER_RE,
    re.compile(r"(?i)^[ \t]*claude-session:[ \t]*.*$"),
    re.compile(r"(?i)^[ \t]*🤖[ \t]*generated[ \t]+(?:with|by)\b.*$"),
    re.compile(
        r"(?i)^[ \t]*(?:[-*•>][ \t]*)?(?:🤖[ \t]*)?generated[ \t]+(?:with|by)[ \t]+\[?"
        r"(?:claude(?:\s+code)?|codex|cursor|github\s+copilot|copilot|"
        r"gemini(?:\s+cli)?|aider|windsurf|cline|opencode)\b.*$"
    ),
)
API_BASE = "https://api.github.com"


def find_forbidden_trailers(text: str | None) -> list[str]:
    """Return every line matching a forbidden trailer or auto-injected bot banner."""
    if not text:
        return []
    matches: list[str] = []
    for raw_line in text.splitlines():
        if any(pat.match(raw_line) for pat in FORBIDDEN_LINE_PATTERNS):
            matches.append(raw_line.strip())
    return matches


def _github_get(url: str, token: str) -> tuple[Any, str | None]:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "human-in-command-commit-hygiene",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        link = resp.headers.get("Link")
        return data, link


def _next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        if 'rel="next"' in part:
            m = re.search(r"<([^>]+)>", part)
            if m:
                return m.group(1)
    return None


def check_pr_data(pr_body: str | None, commits: list[dict[str, Any]]) -> list[str]:
    """Return a list of violation descriptions for a pull request."""
    violations: list[str] = []

    for line in find_forbidden_trailers(pr_body):
        violations.append(f"PR body contains forbidden trailer: {line}")

    for item in commits:
        sha = str(item.get("sha", "unknown"))[:12]
        message = (item.get("commit") or {}).get("message", "")
        for line in find_forbidden_trailers(message):
            violations.append(f"Commit {sha} contains forbidden trailer: {line}")

    return violations


def run_check_pr(repo: str, pr_number: int, token: str) -> int:
    pr_url = f"{API_BASE}/repos/{repo}/pulls/{pr_number}"
    pr_data, _ = _github_get(pr_url, token)

    commits: list[dict[str, Any]] = []
    commits_url: str | None = f"{API_BASE}/repos/{repo}/pulls/{pr_number}/commits?per_page=100"
    while commits_url:
        page, link = _github_get(commits_url, token)
        commits.extend(page)
        commits_url = _next_link(link)

    violations = check_pr_data(pr_data.get("body"), commits)
    if violations:
        for v in violations:
            print(f"::error::{v}", file=sys.stderr)
        return 1

    print(
        f"commit-hygiene: PR #{pr_number} ({len(commits)} commit(s) + PR body) is clean."
    )
    return 0


def run_check_message(path: Path) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    matches = find_forbidden_trailers(text)
    if matches:
        for line in matches:
            print(f"error: forbidden trailer: {line}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print("usage: commit_hygiene.py <check-pr|check-message <path>>", file=sys.stderr)
        return 2

    cmd = args[0]
    if cmd == "check-message":
        if len(args) != 2:
            print("usage: commit_hygiene.py check-message <path>", file=sys.stderr)
            return 2
        return run_check_message(Path(args[1]))

    if cmd == "check-pr":
        token = os.environ.get("GITHUB_TOKEN", "")
        repo = os.environ.get("COMMIT_HYGIENE_REPOSITORY", "")
        pr_raw = os.environ.get("COMMIT_HYGIENE_PR_NUMBER", "")
        if not token or not repo or not pr_raw.isdigit():
            print(
                "error: GITHUB_TOKEN, COMMIT_HYGIENE_REPOSITORY, and numeric "
                "COMMIT_HYGIENE_PR_NUMBER are required",
                file=sys.stderr,
            )
            return 2
        return run_check_pr(repo, int(pr_raw), token)

    print(f"error: unknown command {cmd!r}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
