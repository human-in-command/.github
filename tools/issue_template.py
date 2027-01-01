#!/usr/bin/env python3
"""Check that issues follow the organization's issue forms.

An issue is compliant when its body contains every required section of at
least one applicable form. Required sections (``### <label>`` headings) are
deduced from the form YAML in ``.github/ISSUE_TEMPLATE/``: fields marked
``validations.required`` and checkbox fields with a ``required`` option.

Applicable forms:
- bots and Epic issues (type Epic or `epic` label) are exempt;
- type Bug maps to the Bug report form;
- type Feature, type Task or the `study` label map to the Feature form;
- anything else may satisfy any non-Epic form.

A section added after the forms went live is required only for issues created
since its date in ``HEADINGS_REQUIRED_SINCE``. ``issue_content.py`` then checks
what the newest sections say.

Three modes:
- ``check``: pure validation of one issue body (CLI arguments or the
  ISSUE_BODY, ISSUE_LABELS, ISSUE_TYPE, ISSUE_AUTHOR_TYPE variables);
  exits 1 when the issue would be labeled `needs-template`. Run it before
  publishing an issue.
- ``apply``: fetches the issue through the GitHub API (the title and the
  body never reach a shell), then adds or removes the `needs-template`
  label and keeps a single comment listing the missing sections of the
  closest form (updated, never duplicated). A recent issue of the team is
  also closed until it is complete, whatever tool created it, then opened
  again. The refused gate of its open pull requests then runs again.
- ``gate``: refuses a pull request of the team (exit ``GATE_REFUSED``) while
  an issue it closes, opened by the team, does not follow a form. Every other
  pull request passes with the same sentence, and so does a failed read.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
from typing import Any

import yaml

import issue_content

LABEL_NAME = "needs-template"
COMMENT_MARKER = "<!-- org-issue-template-check -->"
# Labels that override the type-derived form.
EXEMPT_LABELS = frozenset({"epic"})
FEATURE_LABELS = frozenset({"study"})
# The Epic form is reserved for typed Epic issues: an untyped issue must not
# pass the check by filling only "Goal" and "Done when".
RESTRICTED_FORM_TYPES = frozenset({"epic"})
# Sections added to the forms later, with the date they became required: an
# issue created before that date is not flagged for missing one.
HEADINGS_REQUIRED_SINCE = {
    "Who raised this?": datetime(2026, 12, 25, tzinfo=timezone.utc),
    issue_content.SUMMARY_HEADING: datetime(2027, 1, 1, 18, tzinfo=timezone.utc),
    issue_content.SCREEN_HEADING: datetime(2027, 1, 1, 18, tzinfo=timezone.utc),
}
WORKFLOW_ACTOR = "github-actions[bot]"
TEAM_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
GATE_REFUSED = 3
GATE_PASSED = "OK: nothing to fix in an issue before merging"
GATE_WORKFLOW = "issue-gate.yml"
CLOSED_ISSUE = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)\b", re.IGNORECASE
)
TITLE_ISSUE = re.compile(r"\(#(\d+)\)\s*$")

API_BASE_URL = "https://api.github.com"
_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATES_DIR = _REPO_ROOT / ".github" / "ISSUE_TEMPLATE"
DEFAULT_LABELS_FILE = _REPO_ROOT / "labels.yml"
_DEFAULT_LABEL_COLOR = "d93f0b"
_DEFAULT_LABEL_DESCRIPTION = "Issue does not follow one of the issue forms"


@dataclass(frozen=True)
class IssueForm:
    filename: str
    name: str
    form_type: str
    required_headings: tuple[str, ...]


@dataclass(frozen=True)
class Verdict:
    exempt: bool
    compliant: bool
    closest: IssueForm | None
    missing: tuple[str, ...]
    problems: tuple[str, ...] = ()


class GitHubError(RuntimeError):
    """A GitHub API call failed."""


def _form_type_from_filename(filename: str) -> str:
    """Issue type of a form, derived from its filename.

    GitHub rejects a ``type`` key in issue forms, so the type this check
    maps issues to comes from the filename instead: ``1_bug_report.yml``
    is a Bug form, ``2_feature.yml`` a Feature form, ``3_epic.yml`` an
    Epic form. An unknown filename carries no type.
    """
    stem = Path(filename).stem.lower()
    if "bug" in stem:
        return "Bug"
    if "epic" in stem:
        return "Epic"
    if "feature" in stem:
        return "Feature"
    return ""


def parse_form(text: str, filename: str = "<memory>") -> IssueForm | None:
    """Parse one issue form; None when the file is not a form."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("body"), list):
        return None

    headings: list[str] = []
    for item in data["body"]:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") or {}
        label = attrs.get("label")
        if not isinstance(label, str) or not label.strip():
            continue  # markdown blocks and unlabeled fields carry no heading
        if item.get("type") == "checkboxes":
            options = attrs.get("options") or []
            required = any(
                isinstance(opt, dict) and opt.get("required") is True
                for opt in options
            )
        else:
            validations = item.get("validations") or {}
            required = validations.get("required") is True
        if required:
            headings.append(label.strip())

    name = data.get("name")
    return IssueForm(
        filename=filename,
        name=name.strip() if isinstance(name, str) and name.strip() else filename,
        form_type=_form_type_from_filename(filename),
        required_headings=tuple(headings),
    )


def load_forms(directory: Path) -> list[IssueForm]:
    """Load every parseable form of the directory, in filename order."""
    forms: list[IssueForm] = []
    files = sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and path.suffix in {".yml", ".yaml"}
    )
    for path in files:
        form = parse_form(path.read_text(encoding="utf-8"), path.name)
        if form is None:
            print(f"warning: skipping non-form file {path.name}", file=sys.stderr)
        else:
            forms.append(form)
    return forms


def heading_present(body: str, label: str) -> bool:
    """Whether the body carries the form section as a `### <label>` heading."""
    pattern = re.compile(r"(?im)^###[ \t]+" + re.escape(label) + r"[ \t]*\r?$")
    return pattern.search(body or "") is not None


def _required_headings(
    form: IssueForm, created_at: datetime | None
) -> tuple[str, ...]:
    """Required sections of a form for an issue created at that time.

    Without a creation time (an issue not created yet), all of them apply.
    """
    if created_at is None:
        return form.required_headings
    return tuple(
        heading
        for heading in form.required_headings
        if heading not in HEADINGS_REQUIRED_SINCE
        or created_at >= HEADINGS_REQUIRED_SINCE[heading]
    )


def _candidate_forms(
    forms: list[IssueForm], issue_type: str, labels_norm: frozenset[str]
) -> list[IssueForm]:
    """Forms an issue may satisfy, given its type and labels (both lowercased)."""
    unrestricted = [
        form for form in forms if form.form_type.lower() not in RESTRICTED_FORM_TYPES
    ]
    if issue_type == "bug":
        mapped = [form for form in forms if form.form_type.lower() == "bug"]
    elif issue_type in ("feature", "task") or labels_norm & FEATURE_LABELS:
        mapped = [form for form in forms if form.form_type.lower() == "feature"]
    else:
        return unrestricted
    # A mapped form missing from the repository (not merged yet) must not
    # block every issue: fall back to the unrestricted forms.
    return mapped or unrestricted


def evaluate_issue(
    body: str,
    labels: list[str],
    issue_type: str,
    author_type: str,
    forms: list[IssueForm],
    created_at: datetime | None = None,
) -> Verdict:
    """Decide whether an issue follows one of the applicable forms."""
    if (author_type or "").strip().lower() == "bot":
        return Verdict(exempt=True, compliant=True, closest=None, missing=())
    labels_norm = frozenset(
        str(label).strip().lower() for label in labels if str(label).strip()
    )
    issue_type_norm = (issue_type or "").strip().lower()
    if issue_type_norm == "epic" or labels_norm & EXEMPT_LABELS:
        return Verdict(exempt=True, compliant=True, closest=None, missing=())

    closest: IssueForm | None = None
    closest_missing: tuple[str, ...] = ()
    closest_problems: tuple[str, ...] = ()
    closest_present = -1
    compliant = False
    for form in _candidate_forms(forms, issue_type_norm, labels_norm):
        required = _required_headings(form, created_at)
        missing = tuple(
            heading for heading in required if not heading_present(body, heading)
        )
        problems = (
            issue_content.blocking_problems(body)
            if issue_content.SUMMARY_HEADING in required
            else ()
        )
        if not missing and not problems:
            compliant = True
        present = len(required) - len(missing)
        if present > closest_present:  # ties keep the first form in filename order
            closest, closest_missing, closest_present = form, missing, present
            closest_problems = problems
    return Verdict(
        exempt=False,
        compliant=compliant,
        closest=closest,
        missing=closest_missing,
        problems=closest_problems,
    )


def comment_markdown(verdict: Verdict, closed: bool = False) -> str:
    """The single upserted comment: closest form and its missing sections."""
    assert verdict.closest is not None
    form = verdict.closest
    lines = [
        COMMENT_MARKER,
        "This issue is closed until it is complete. Edit it: it opens again by itself."
        if closed
        else "This issue does not follow an organization issue form yet.",
        "",
        f"The closest form is **{form.name}** "
        f"(`.github/ISSUE_TEMPLATE/{form.filename}`). To add:",
        "",
    ]
    lines += [f"- the section `### {heading}`" for heading in verdict.missing]
    lines += [f"- {problem}" for problem in verdict.problems]
    lines += [
        "",
        "Edit the issue to fill in one of the forms. With `gh issue create`, "
        "reproduce the form's `###` headings in the body. The "
        f"`{LABEL_NAME}` label is removed automatically once the issue is "
        "complete.",
        "",
    ]
    if not closed:
        lines += [
            "If you are not part of the team, this is only advice: nothing is "
            "refused, and we can complete the issue for you.",
            "",
        ]
    return "\n".join(lines)


def label_spec(labels_file: Path) -> tuple[str, str]:
    """Color and description of LABEL_NAME from labels.yml, with defaults."""
    try:
        data = yaml.safe_load(labels_file.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return _DEFAULT_LABEL_COLOR, _DEFAULT_LABEL_DESCRIPTION
    if not isinstance(data, list):
        return _DEFAULT_LABEL_COLOR, _DEFAULT_LABEL_DESCRIPTION
    for entry in data:
        if not isinstance(entry, dict) or entry.get("name") != LABEL_NAME:
            continue
        color = entry.get("color")
        description = entry.get("description")
        if isinstance(color, str) and re.fullmatch(r"[0-9a-fA-F]{6}", color):
            return color.lower(), description if isinstance(description, str) else ""
    return _DEFAULT_LABEL_COLOR, _DEFAULT_LABEL_DESCRIPTION


def github_request(
    method: str, path: str, token: str, payload: dict | None = None
) -> Any:
    """One authenticated GitHub API request; raises GitHubError on failure."""
    request = urllib.request.Request(
        f"{API_BASE_URL}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
    )
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("User-Agent", "issue-template-check")
    try:
        with urllib.request.urlopen(request) as response:
            raw = response.read().decode()
            return json.loads(raw) if raw else None
    except urllib.error.URLError as err:
        if not isinstance(err, urllib.error.HTTPError):
            raise GitHubError(f"{method} {path}: {err.reason}") from err
        detail = err.read().decode(errors="replace")
        try:
            message = json.loads(detail).get("message", detail)
        except json.JSONDecodeError:
            message = detail
        raise GitHubError(f"{method} {path}: HTTP {err.code}: {message}") from err


def _type_name(value: object) -> str:
    """The issue type name, from either a REST object or a plain string."""
    if isinstance(value, dict):
        name = value.get("name")
        return name if isinstance(name, str) else ""
    return value if isinstance(value, str) else ""


def _creation_time(value: object) -> datetime | None:
    """Creation time of an issue from the API's ISO 8601 text."""
    if not isinstance(value, str) or not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _find_own_comment(token: str, repository: str, number: int) -> int | None:
    """Id of this workflow's comment (marker and bot author), if any."""
    page = 1
    while True:
        comments = github_request(
            "GET",
            f"/repos/{repository}/issues/{number}/comments"
            f"?per_page=100&page={page}",
            token,
        )
        for comment in comments or []:
            user = comment.get("user") or {}
            if (comment.get("body") or "").startswith(COMMENT_MARKER) and user.get(
                "type"
            ) == "Bot":
                return comment["id"]
        if not comments or len(comments) < 100:
            return None
        page += 1


def _ensure_label_exists(token: str, repository: str) -> None:
    """Create LABEL_NAME on the repository when it is missing."""
    try:
        github_request("GET", f"/repos/{repository}/labels/{LABEL_NAME}", token)
        return
    except GitHubError as err:
        if "HTTP 404" not in str(err):
            raise
    color, description = label_spec(DEFAULT_LABELS_FILE)
    github_request(
        "POST",
        f"/repos/{repository}/labels",
        token,
        {"name": LABEL_NAME, "color": color, "description": description},
    )


def _remove_label_and_comment(
    token: str, repository: str, number: int, has_label: bool
) -> None:
    if has_label:
        github_request(
            "DELETE",
            f"/repos/{repository}/issues/{number}/labels/{LABEL_NAME}",
            token,
        )
    comment_id = _find_own_comment(token, repository, number)
    if comment_id is not None:
        github_request(
            "DELETE", f"/repos/{repository}/issues/comments/{comment_id}", token
        )


def _label_names(issue: dict[str, Any]) -> list[str]:
    return [
        label["name"]
        for label in issue.get("labels") or []
        if isinstance(label, dict) and isinstance(label.get("name"), str)
    ]


def _evaluate_api_issue(issue: dict[str, Any], forms: list[IssueForm]) -> Verdict:
    return evaluate_issue(
        body=issue.get("body") or "",
        labels=_label_names(issue),
        issue_type=_type_name(issue.get("type")),
        author_type=(issue.get("user") or {}).get("type") or "",
        forms=forms,
        created_at=_creation_time(issue.get("created_at")),
    )


def closes_while_incomplete(issue: dict[str, Any]) -> bool:
    """A team issue, recent enough for the summary to be required."""
    created_at = _creation_time(issue.get("created_at"))
    return (
        issue.get("author_association") in TEAM_ASSOCIATIONS
        and created_at is not None
        and created_at >= HEADINGS_REQUIRED_SINCE[issue_content.SUMMARY_HEADING]
    )


def closed_by_the_check(issue: dict[str, Any]) -> bool:
    return (
        issue.get("state") == "closed"
        and LABEL_NAME in _label_names(issue)
        and (issue.get("closed_by") or {}).get("login") == WORKFLOW_ACTOR
    )


def _set_state(token: str, repository: str, number: int, **state: str) -> None:
    github_request("PATCH", f"/repos/{repository}/issues/{number}", token, state)


def closed_issues(pull: dict[str, Any]) -> list[int]:
    """Issues a pull request closes: closing words, or `(#N)` ending the title."""
    numbers: list[str] = CLOSED_ISSUE.findall(pull.get("body") or "")
    numbers += TITLE_ISSUE.findall(pull.get("title") or "")
    return sorted({int(number) for number in numbers})


def is_gated(pull: dict[str, Any], repository: str) -> bool:
    """A branch of the repository itself (the team), not meant for a release."""
    head = (pull.get("head") or {}).get("repo") or {}
    base = (pull.get("base") or {}).get("ref") or ""
    return head.get("full_name") == repository and not base.startswith("release/")


def refused_issues(
    repository: str, pull: dict[str, Any], forms: list[IssueForm], token: str
) -> dict[int, Verdict]:
    refused: dict[int, Verdict] = {}
    for number in closed_issues(pull):
        try:
            issue = github_request("GET", f"/repos/{repository}/issues/{number}", token)
        except GitHubError as err:
            print(f"::warning::{err}")
            continue
        if (
            "pull_request" in issue
            or not (issue.get("state") == "open" or closed_by_the_check(issue))
            or issue.get("author_association") not in TEAM_ASSOCIATIONS
        ):
            continue
        verdict = _evaluate_api_issue(issue, forms)
        if not verdict.exempt and not verdict.compliant:
            refused[number] = verdict
    return refused


def run_gate(repository: str, number: int, forms: list[IssueForm], token: str) -> int:
    """Number 0 stands for a merge queue: its pull requests passed already."""
    refused: dict[int, Verdict] = {}
    if number:
        pull = github_request("GET", f"/repos/{repository}/pulls/{number}", token)
        if is_gated(pull, repository):
            refused = refused_issues(repository, pull, forms, token)
    if not refused:
        print(GATE_PASSED)
        return 0
    for issue_number, verdict in refused.items():
        print(f"Complete issue #{issue_number}, this check then runs again by itself:")
        for heading in verdict.missing:
            print(f"  - the section ### {heading}")
        for problem in verdict.problems:
            print(f"  - {problem}")
    return GATE_REFUSED


def rerun_gates(repository: str, number: int, token: str) -> None:
    """Run again the refused gate of the open pull requests closing an issue."""
    pulls = github_request(
        "GET", f"/repos/{repository}/pulls?state=open&per_page=100", token
    )
    for pull in pulls or []:
        if number not in closed_issues(pull) or not is_gated(pull, repository):
            continue
        runs = github_request(
            "GET",
            f"/repos/{repository}/actions/workflows/{GATE_WORKFLOW}/runs"
            f"?head_sha={pull['head']['sha']}&per_page=1",
            token,
        )
        for run in runs.get("workflow_runs") or []:
            if run.get("conclusion") == "failure":
                github_request(
                    "POST",
                    f"/repos/{repository}/actions/runs/{run['id']}/rerun-failed-jobs",
                    token,
                )


def run_apply(repository: str, number: int, forms: list[IssueForm], token: str) -> int:
    """Fetch the issue, check it, then apply the label and the comment."""
    issue = github_request("GET", f"/repos/{repository}/issues/{number}", token)
    was_closed = closed_by_the_check(issue)
    if issue.get("state") != "open" and not was_closed:
        print(f"issue #{number} is not open: nothing to do")
        return 0

    has_label = LABEL_NAME in _label_names(issue)
    verdict = _evaluate_api_issue(issue, forms)

    if verdict.exempt or verdict.compliant:
        reason = "exempt (bot or epic)" if verdict.exempt else "follows a form"
        print(f"issue #{number}: {reason}: label and comment removed if present")
        if was_closed:
            _set_state(token, repository, number, state="open")
        _remove_label_and_comment(token, repository, number, has_label)
        try:
            rerun_gates(repository, number, token)
        except GitHubError as err:
            print(f"::warning::{err}")
        return 0

    assert verdict.closest is not None
    print(
        f"issue #{number}: to complete for form {verdict.closest.name!r}: "
        f"{'; '.join(verdict.missing + verdict.problems)}"
    )
    if not has_label:
        _ensure_label_exists(token, repository)
        github_request(
            "POST",
            f"/repos/{repository}/issues/{number}/labels",
            token,
            {"labels": [LABEL_NAME]},
        )
    closes = closes_while_incomplete(issue)
    body = comment_markdown(verdict, closes)
    comment_id = _find_own_comment(token, repository, number)
    if comment_id is None:
        github_request(
            "POST",
            f"/repos/{repository}/issues/{number}/comments",
            token,
            {"body": body},
        )
    else:
        github_request(
            "PATCH",
            f"/repos/{repository}/issues/comments/{comment_id}",
            token,
            {"body": body},
        )
    if closes and not was_closed:
        _set_state(
            token, repository, number, state="closed", state_reason="not_planned"
        )
    return 0


def run_check(args: argparse.Namespace, forms: list[IssueForm]) -> int:
    """Pure validation; exit 1 when the issue would be labeled."""
    if args.body_file is not None:
        body = args.body_file.read_text(encoding="utf-8")
    elif args.body is not None:
        body = args.body
    else:
        body = os.environ.get("ISSUE_BODY", "")
    raw_labels = (
        args.labels if args.labels is not None else os.environ.get("ISSUE_LABELS", "")
    )
    labels = [part.strip() for part in raw_labels.split(",") if part.strip()]
    issue_type = (
        args.type if args.type is not None else os.environ.get("ISSUE_TYPE", "")
    )
    author_type = (
        args.author_type
        if args.author_type is not None
        else os.environ.get("ISSUE_AUTHOR_TYPE", "User")
    )

    internal_words = (
        args.title_words.read_text(encoding="utf-8").splitlines()
        if args.title_words is not None
        else []
    )
    for note in issue_content.advice(
        args.title, body, [word.strip() for word in internal_words if word.strip()]
    ):
        print(f"ADVICE: {note}")

    verdict = evaluate_issue(body, labels, issue_type, author_type, forms)
    if verdict.exempt:
        print("OK: exempt (bot or epic)")
        return 0
    assert verdict.closest is not None
    if verdict.compliant:
        print(f"OK: follows form {verdict.closest.name!r}")
        return 0
    print(f"NEEDS-TEMPLATE: closest form {verdict.closest.name!r}, to add:")
    for heading in verdict.missing:
        print(f"  - ### {heading}")
    for problem in verdict.problems:
        print(f"  - {problem}")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check that issues follow the organization's issue forms."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    check_cmd = sub.add_parser("check", help="Validate one issue body (pure check)")
    check_cmd.add_argument(
        "--body", default=None, help="issue body (defaults to ISSUE_BODY)"
    )
    check_cmd.add_argument(
        "--body-file", type=Path, default=None, help="file holding the issue body"
    )
    check_cmd.add_argument("--title", default="", help="issue title, for advice only")
    check_cmd.add_argument(
        "--title-words",
        type=Path,
        default=None,
        help="file of internal words to avoid in a title, one per line (advice only)",
    )
    check_cmd.add_argument(
        "--labels",
        default=None,
        help="comma-separated label names (defaults to ISSUE_LABELS)",
    )
    check_cmd.add_argument(
        "--type", default=None, help="issue type (defaults to ISSUE_TYPE)"
    )
    check_cmd.add_argument(
        "--author-type",
        default=None,
        help="author type, User or Bot (defaults to ISSUE_AUTHOR_TYPE)",
    )
    check_cmd.add_argument(
        "--templates-dir",
        type=Path,
        default=DEFAULT_TEMPLATES_DIR,
        help=f"forms directory (defaults to {DEFAULT_TEMPLATES_DIR})",
    )

    apply_cmd = sub.add_parser(
        "apply", help="Check one issue through the API and apply label and comment"
    )
    apply_cmd.add_argument(
        "--repository",
        default=None,
        help="owner/repository (defaults to ISSUE_CHECK_REPOSITORY)",
    )
    apply_cmd.add_argument(
        "--issue",
        type=int,
        default=None,
        help="issue number (defaults to ISSUE_CHECK_NUMBER)",
    )
    apply_cmd.add_argument(
        "--templates-dir",
        type=Path,
        default=DEFAULT_TEMPLATES_DIR,
        help=f"forms directory (defaults to {DEFAULT_TEMPLATES_DIR})",
    )

    gate_cmd = sub.add_parser(
        "gate", help="Refuse a team pull request whose issue is incomplete"
    )
    gate_cmd.add_argument(
        "--repository",
        default=None,
        help="owner/repository (defaults to ISSUE_CHECK_REPOSITORY)",
    )
    gate_cmd.add_argument(
        "--pull-request",
        type=int,
        default=None,
        help="number, 0 in a merge queue (defaults to ISSUE_CHECK_PULL_REQUEST)",
    )
    gate_cmd.add_argument(
        "--templates-dir",
        type=Path,
        default=DEFAULT_TEMPLATES_DIR,
        help=f"forms directory (defaults to {DEFAULT_TEMPLATES_DIR})",
    )

    args = parser.parse_args(argv)
    try:
        forms = load_forms(args.templates_dir)
    except OSError as err:
        print(f"ERROR: cannot read the forms directory: {err}", file=sys.stderr)
        return 1
    if not forms:
        print(
            f"ERROR: no issue form found in {args.templates_dir}", file=sys.stderr
        )
        return 1

    if args.cmd == "check":
        return run_check(args, forms)

    repository = args.repository or os.environ.get("ISSUE_CHECK_REPOSITORY", "")
    given, variable = (
        (args.issue, "ISSUE_CHECK_NUMBER")
        if args.cmd == "apply"
        else (args.pull_request, "ISSUE_CHECK_PULL_REQUEST")
    )
    raw_number = str(given) if given is not None else os.environ.get(variable, "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not repository or not raw_number.isdigit() or not token:
        print(
            f"ERROR: {args.cmd} needs --repository, a number and GITHUB_TOKEN",
            file=sys.stderr,
        )
        return 1
    run = run_apply if args.cmd == "apply" else run_gate
    try:
        return run(repository, int(raw_number), forms, token)
    except GitHubError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
