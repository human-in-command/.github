#!/usr/bin/env python3
"""Unit tests for tools/issue_template.py."""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import issue_template  # noqa: E402

BUG_FORM_YAML = """\
name: Bug report
description: Something does not work as documented.
body:
  - type: markdown
    attributes:
      value: Never paste secrets.
  - type: textarea
    id: what
    attributes:
      label: What happened?
    validations:
      required: true
  - type: textarea
    id: steps
    attributes:
      label: Steps to reproduce
    validations:
      required: true
  - type: textarea
    id: expected
    attributes:
      label: Expected behavior
    validations:
      required: true
  - type: textarea
    id: output
    attributes:
      label: Output or logs (redacted)
      render: shell
  - type: input
    id: version
    attributes:
      label: Version and platform
    validations:
      required: true
  - type: checkboxes
    id: checks
    attributes:
      label: Checks
      options:
        - label: I searched existing issues and this is not a duplicate.
          required: true
        - label: This report contains no secrets, tokens or personal data.
          required: true
"""

FEATURE_FORM_YAML = """\
name: Feature or task
description: Validated work for the backlog (maintainers).
body:
  - type: textarea
    id: problem
    attributes:
      label: Problem or need
    validations:
      required: true
  - type: textarea
    id: behavior
    attributes:
      label: Proposed behavior
    validations:
      required: true
  - type: textarea
    id: acceptance
    attributes:
      label: Acceptance criteria
    validations:
      required: true
  - type: checkboxes
    id: checks
    attributes:
      label: Checks
      options:
        - label: This issue contains no secrets, tokens or personal data.
          required: true
"""

EPIC_FORM_YAML = """\
name: Epic
description: A larger goal split into sub-issues (maintainers).
body:
  - type: textarea
    id: goal
    attributes:
      label: Goal
    validations:
      required: true
  - type: textarea
    id: scope
    attributes:
      label: Scope
  - type: textarea
    id: done
    attributes:
      label: Done when
    validations:
      required: true
"""


def _forms_dir() -> Path:
    """A temporary directory holding the three organization forms."""
    directory = Path(tempfile.mkdtemp(prefix="issue-forms-"))
    (directory / "1_bug_report.yml").write_text(BUG_FORM_YAML, encoding="utf-8")
    (directory / "2_feature.yml").write_text(FEATURE_FORM_YAML, encoding="utf-8")
    (directory / "3_epic.yml").write_text(EPIC_FORM_YAML, encoding="utf-8")
    return directory


def _evaluate(body: str, **overrides):
    """evaluate_issue over the three forms, with overridable arguments."""
    forms = issue_template.load_forms(_forms_dir())
    arguments = {
        "body": body,
        "labels": [],
        "issue_type": "",
        "author_type": "User",
        "forms": forms,
    }
    arguments.update(overrides)
    return issue_template.evaluate_issue(**arguments)


def _bug_body() -> str:
    return (
        "### What happened?\ncrash\n\n### Steps to reproduce\nrun it\n\n"
        "### Expected behavior\nno crash\n\n### Version and platform\n0.4.0\n\n"
        "### Output or logs (redacted)\n```\nboom\n```\n\n"
        "### Checks\n- [x] searched\n- [x] no secrets\n"
    )


def _feature_body() -> str:
    return (
        "### Problem or need\nmissing\n\n### Proposed behavior\nadd it\n\n"
        "### Acceptance criteria\nworks\n\n### Checks\n- [x] no secrets\n"
    )


class ParseFormTests(unittest.TestCase):
    def test_bug_form_required_headings(self) -> None:
        form = issue_template.parse_form(BUG_FORM_YAML, "1_bug_report.yml")
        assert form is not None
        self.assertEqual(form.name, "Bug report")
        self.assertEqual(form.form_type, "Bug")
        self.assertEqual(
            form.required_headings,
            (
                "What happened?",
                "Steps to reproduce",
                "Expected behavior",
                "Version and platform",
                "Checks",
            ),
        )

    def test_checkbox_options_make_the_heading_required(self) -> None:
        form = issue_template.parse_form(FEATURE_FORM_YAML, "2_feature.yml")
        assert form is not None
        self.assertEqual(form.form_type, "Feature")
        self.assertEqual(
            form.required_headings,
            ("Problem or need", "Proposed behavior", "Acceptance criteria", "Checks"),
        )

    def test_optional_fields_are_not_required(self) -> None:
        form = issue_template.parse_form(EPIC_FORM_YAML, "3_epic.yml")
        assert form is not None
        self.assertEqual(form.form_type, "Epic")
        self.assertEqual(form.required_headings, ("Goal", "Done when"))

    def test_non_form_files_are_rejected(self) -> None:
        self.assertIsNone(issue_template.parse_form("blank_issues_enabled: false\n"))
        self.assertIsNone(issue_template.parse_form("not: [valid, yaml\n"))
        self.assertIsNone(issue_template.parse_form("- a\n- b\n"))

    def test_load_forms_skips_non_forms_and_sorts_by_filename(self) -> None:
        directory = _forms_dir()
        (directory / "config.yml").write_text(
            "blank_issues_enabled: false\n", encoding="utf-8"
        )
        (directory / "0_broken.yml").write_text("oops: [\n", encoding="utf-8")
        forms = issue_template.load_forms(directory)
        self.assertEqual(
            [form.filename for form in forms],
            ["1_bug_report.yml", "2_feature.yml", "3_epic.yml"],
        )


class HeadingPresentTests(unittest.TestCase):
    def test_matches_heading_variants(self) -> None:
        for body in (
            "### What happened?\ntext",
            "### what happened?\ntext",
            "### What happened?  \ntext",
            "### What happened?\r\ntext",
            "intro\n### What happened?",
        ):
            with self.subTest(body=body):
                self.assertTrue(issue_template.heading_present(body, "What happened?"))

    def test_rejects_lookalikes(self) -> None:
        for body in (
            "**What happened?**",
            "#### What happened?",
            "## What happened?",
            "### What happened? extra",
            "### What happened",
            "The ### What happened? inline",
        ):
            with self.subTest(body=body):
                self.assertFalse(
                    issue_template.heading_present(body, "What happened?")
                )

    def test_empty_body(self) -> None:
        self.assertFalse(issue_template.heading_present("", "Goal"))
        self.assertFalse(issue_template.heading_present(None, "Goal"))


class EvaluateIssueTests(unittest.TestCase):
    def test_compliant_bug_body_without_type(self) -> None:
        verdict = _evaluate(_bug_body())
        self.assertFalse(verdict.exempt)
        self.assertTrue(verdict.compliant)
        self.assertEqual(verdict.closest.name, "Bug report")

    def test_compliant_feature_body_without_type(self) -> None:
        verdict = _evaluate(_feature_body())
        self.assertTrue(verdict.compliant)

    def test_type_bug_maps_to_the_bug_form_only(self) -> None:
        verdict = _evaluate(_feature_body(), issue_type="Bug")
        self.assertFalse(verdict.compliant)
        assert verdict.closest is not None
        self.assertEqual(verdict.closest.name, "Bug report")
        self.assertNotIn("Problem or need", verdict.missing)

    def test_type_feature_maps_to_the_feature_form(self) -> None:
        self.assertTrue(_evaluate(_feature_body(), issue_type="Feature").compliant)
        self.assertFalse(_evaluate(_bug_body(), issue_type="Feature").compliant)

    def test_type_task_follows_the_feature_form(self) -> None:
        self.assertTrue(_evaluate(_feature_body(), issue_type="Task").compliant)
        self.assertFalse(_evaluate(_bug_body(), issue_type="Task").compliant)

    def test_study_label_follows_the_feature_form(self) -> None:
        self.assertTrue(_evaluate(_feature_body(), labels=["study"]).compliant)
        self.assertFalse(_evaluate(_bug_body(), labels=["study"]).compliant)

    def test_epic_body_does_not_clear_an_untyped_issue(self) -> None:
        body = "### Goal\nship\n\n### Done when\ndone\n"
        self.assertFalse(_evaluate(body).compliant)

    def test_exemptions(self) -> None:
        self.assertTrue(_evaluate(_bug_body(), author_type="Bot").exempt)
        self.assertTrue(_evaluate("anything", issue_type="Epic").exempt)
        self.assertTrue(_evaluate("anything", issue_type="epic").exempt)
        self.assertTrue(_evaluate("anything", labels=["Epic"]).exempt)
        for verdict in (
            _evaluate(_bug_body(), author_type="Bot"),
            _evaluate("anything", issue_type="Epic"),
        ):
            self.assertTrue(verdict.compliant)
            self.assertIsNone(verdict.closest)

    def test_closest_form_is_the_one_with_most_sections_present(self) -> None:
        partial_bug = (
            "### What happened?\ncrash\n\n### Version and platform\n0.4.0\n"
        )
        verdict = _evaluate(partial_bug)
        self.assertFalse(verdict.compliant)
        assert verdict.closest is not None
        self.assertEqual(verdict.closest.name, "Bug report")
        self.assertEqual(
            verdict.missing,
            ("Steps to reproduce", "Expected behavior", "Checks"),
        )

    def test_tie_keeps_the_first_form_in_filename_order(self) -> None:
        verdict = _evaluate("")
        assert verdict.closest is not None
        self.assertEqual(verdict.closest.filename, "1_bug_report.yml")

    def test_missing_type_without_labels_accepts_any_unrestricted_form(self) -> None:
        # Neither form complete: non-compliant, but both are candidates.
        verdict = _evaluate("### Goal\nonly an epic-ish body\n")
        self.assertFalse(verdict.compliant)


class LaterHeadingTests(unittest.TestCase):
    """The real forms, with a section that became required at a known date."""

    HEADING = "Who raised this?"
    BEFORE = datetime(2026, 12, 24, 23, 59, 59, tzinfo=timezone.utc)
    SINCE = datetime(2026, 12, 25, tzinfo=timezone.utc)
    SUMMARY_SINCE = datetime(2027, 1, 1, 18, tzinfo=timezone.utc)

    def setUp(self) -> None:
        self.forms = issue_template.load_forms(issue_template.DEFAULT_TEMPLATES_DIR)

    def _missing(self, body: str, issue_type: str, created_at) -> tuple[str, ...]:
        return _evaluate(
            body, issue_type=issue_type, forms=self.forms, created_at=created_at
        ).missing

    def test_older_issue_is_not_flagged(self) -> None:
        self.assertEqual(self._missing(_bug_body(), "Bug", self.BEFORE), ())
        self.assertEqual(self._missing(_feature_body(), "Feature", self.BEFORE), ())

    def test_new_issue_needs_the_section(self) -> None:
        for created_at in (self.SINCE, self.SUMMARY_SINCE - timedelta(seconds=1)):
            for body, issue_type in ((_bug_body(), "Bug"), (_feature_body(), "Task")):
                with self.subTest(created_at=created_at, issue_type=issue_type):
                    self.assertEqual(
                        self._missing(body, issue_type, created_at), (self.HEADING,)
                    )
                    complete = f"{body}\n### {self.HEADING}\n\nAn agent\n"
                    self.assertEqual(
                        self._missing(complete, issue_type, created_at), ()
                    )

    def test_summary_and_screen_are_required_from_their_date(self) -> None:
        body = f"{_feature_body()}\n### {self.HEADING}\n\nAn agent\n"
        for created_at in (self.SUMMARY_SINCE, None):
            with self.subTest(created_at=created_at):
                self.assertEqual(
                    self._missing(body, "Task", created_at),
                    ("Summary", "Does it change a screen?"),
                )

    def test_content_counts_only_when_the_form_asks_for_a_summary(self) -> None:
        body = (
            f"### Summary\n\n\n### Does it change a screen?\n\nNo\n\n{_feature_body()}"
            f"\n### {self.HEADING}\n\nAn agent\n"
        )
        for created_at, compliant in (
            (self.SUMMARY_SINCE - timedelta(seconds=1), True),
            (self.SUMMARY_SINCE, False),
        ):
            with self.subTest(created_at=created_at):
                verdict = _evaluate(
                    body, issue_type="Task", forms=self.forms, created_at=created_at
                )
                self.assertEqual(verdict.compliant, compliant)
                self.assertEqual(bool(verdict.problems), not compliant)

    def test_every_dated_heading_exists_in_the_forms(self) -> None:
        headings = {h for form in self.forms for h in form.required_headings}
        self.assertLessEqual(set(issue_template.HEADINGS_REQUIRED_SINCE), headings)

    def test_creation_time_reads_the_api_format(self) -> None:
        parse = issue_template._creation_time
        self.assertEqual(parse("2026-12-25T00:00:00Z"), self.SINCE)
        self.assertIsNone(parse(None))


class CommentTests(unittest.TestCase):
    def test_comment_lists_closest_form_and_missing_sections(self) -> None:
        verdict = _evaluate("### What happened?\ncrash\n")
        assert not verdict.exempt and not verdict.compliant
        comment = issue_template.comment_markdown(verdict)
        self.assertTrue(comment.startswith(issue_template.COMMENT_MARKER))
        assert verdict.closest is not None
        self.assertIn("**Bug report**", comment)
        self.assertIn("`.github/ISSUE_TEMPLATE/1_bug_report.yml`", comment)
        for heading in verdict.missing:
            self.assertIn(f"- the section `### {heading}`", comment)
        self.assertIn("needs-template", comment)


class GateTests(unittest.TestCase):
    REPOSITORY = "org/product"

    def _run(self, pull: dict, issue: dict | Exception) -> int:
        def request(method: str, path: str, token: str, payload=None):
            if "/pulls/" in path:
                return pull
            if isinstance(issue, Exception):
                raise issue
            return issue

        forms = issue_template.load_forms(issue_template.DEFAULT_TEMPLATES_DIR)
        with (
            unittest.mock.patch.object(issue_template, "github_request", request),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            code = issue_template.run_gate(self.REPOSITORY, 7, forms, "token")
        self.output = output.getvalue()
        return code

    def _pull(self, **overrides) -> dict:
        return {
            "title": "fix: repair the button (#12)",
            "body": "",
            "head": {"repo": {"full_name": self.REPOSITORY}, "sha": "a" * 40},
            "base": {"ref": "main"},
        } | overrides

    def _issue(self, **overrides) -> dict:
        return {
            "state": "open",
            "body": _feature_body(),
            "labels": [],
            "type": {"name": "Task"},
            "user": {"type": "User"},
            "author_association": "MEMBER",
            "created_at": "2027-02-01T00:00:00Z",
        } | overrides

    def test_refuses_a_team_pull_request_with_an_incomplete_issue(self) -> None:
        self.assertEqual(
            self._run(self._pull(), self._issue()), issue_template.GATE_REFUSED
        )
        self.assertIn("#12", self.output)
        self.assertIn("### Summary", self.output)

    def test_every_other_case_passes_with_the_same_sentence(self) -> None:
        cases = {
            "fork": (self._pull(head={"repo": {"full_name": "x/product"}}), self._issue()),
            "deleted fork": (self._pull(head={"repo": None}), self._issue()),
            "no issue": (self._pull(title="docs: a word"), self._issue()),
            "release branch": (self._pull(base={"ref": "release/1.4"}), self._issue()),
            "outside author": (self._pull(), self._issue(author_association="NONE")),
            "older issue": (self._pull(), self._issue(
                created_at="2026-12-01T00:00:00Z")),
            "closed issue": (self._pull(), self._issue(
                state="closed", labels=[{"name": "needs-template"}],
                closed_by={"login": "someone"})),
            "a pull request": (self._pull(), self._issue(pull_request={})),
        }
        for name, (pull, issue) in cases.items():
            with self.subTest(name):
                self.assertEqual(self._run(pull, issue), 0)
                self.assertEqual(self.output.strip(), issue_template.GATE_PASSED)

    def test_refuses_an_issue_the_check_itself_closed(self) -> None:
        issue = self._issue(
            state="closed",
            labels=[{"name": "needs-template"}],
            closed_by={"login": "github-actions[bot]"},
        )
        self.assertEqual(self._run(self._pull(), issue), issue_template.GATE_REFUSED)

    def test_a_failed_read_never_blocks(self) -> None:
        error = issue_template.GitHubError("HTTP 502")
        self.assertEqual(self._run(self._pull(), error), 0)

    def test_closed_issues(self) -> None:
        for title, body, expected in (
            ("fix: a (#12)", "", [12]),
            ("docs: a", "Fixes #3\n\nCloses: #4, resolves #5", [3, 4, 5]),
            ("docs: a", "Refs #3, see #4, fixes other/repo#9", []),
        ):
            with self.subTest(title=title, body=body):
                self.assertEqual(
                    issue_template.closed_issues({"title": title, "body": body}),
                    expected,
                )

    def test_a_completed_issue_runs_only_its_refused_gates_again(self) -> None:
        pulls = [self._pull(), self._pull(title="fix: other (#13)")]
        for conclusion, expected in (("failure", 1), ("success", 0)):
            posted: list[str] = []

            def request(method: str, path: str, token: str, payload=None):
                if method == "POST":
                    posted.append(path)
                    return None
                if "/runs?" in path:
                    return {"workflow_runs": [{"id": 5, "conclusion": conclusion}]}
                return pulls

            with (
                self.subTest(conclusion),
                unittest.mock.patch.object(issue_template, "github_request", request),
            ):
                issue_template.rerun_gates(self.REPOSITORY, 12, "token")
                self.assertEqual(len(posted), expected)


class ApplyTests(unittest.TestCase):
    COMPLETE = (
        "### Summary\n\n- **What happens:** the list is empty\n"
        "- **For whom:** everyone\n- **What changes:** the list is full\n\n"
        "### Does it change a screen?\n\nNo\n\nNo example: this is a study\n\n"
        f"{_feature_body()}\n### Who raised this?\n\nAn agent\n"
    )

    def _apply(self, **overrides) -> list[tuple[str, str, dict | None]]:
        issue = {
            "state": "open",
            "body": "text",
            "labels": [],
            "type": {"name": "Task"},
            "user": {"type": "User"},
            "author_association": "MEMBER",
            "created_at": "2027-02-01T00:00:00Z",
        } | overrides
        writes: list[tuple[str, str, dict | None]] = []

        def request(method: str, path: str, token: str, payload=None):
            if method != "GET":
                writes.append((method, path.removeprefix("/repos/o/r"), payload))
                return None
            return issue if path.endswith("/issues/5") else []

        forms = issue_template.load_forms(issue_template.DEFAULT_TEMPLATES_DIR)
        with (
            unittest.mock.patch.object(issue_template, "github_request", request),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(issue_template.run_apply("o/r", 5, forms, "token"), 0)
        return writes

    def _states(self, writes: list[tuple[str, str, dict | None]]) -> list[str]:
        return [payload["state"] for _, path, payload in writes
                if path == "/issues/5" and payload]

    def test_an_incomplete_issue_of_the_team_is_closed_with_its_reasons(self) -> None:
        writes = self._apply()
        self.assertEqual(self._states(writes), ["closed"])
        comment = next(p for _, path, p in writes if path == "/issues/5/comments")
        self.assertIn("closed until it is complete", comment["body"])
        self.assertIn("### Summary", comment["body"])
        self.assertEqual(writes[-1][1], "/issues/5")

    def test_outsiders_and_older_issues_stay_open(self) -> None:
        for overrides in (
            {"author_association": "NONE"},
            {"author_association": "CONTRIBUTOR"},
            {"created_at": "2026-12-01T00:00:00Z"},
        ):
            with self.subTest(overrides):
                writes = self._apply(**overrides)
                self.assertEqual(self._states(writes), [])
                self.assertIn(("POST", "/issues/5/labels",
                               {"labels": ["needs-template"]}), writes)

    def test_a_completed_issue_opens_again(self) -> None:
        closed = {
            "state": "closed",
            "labels": [{"name": "needs-template"}],
            "closed_by": {"login": "github-actions[bot]"},
        }
        writes = self._apply(body=self.COMPLETE, **closed)
        self.assertEqual(self._states(writes), ["open"])
        self.assertEqual(self._states(self._apply(**closed)), [])

    def test_an_issue_someone_closed_is_left_alone(self) -> None:
        for body in ("text", self.COMPLETE):
            with self.subTest(body=body):
                self.assertEqual(
                    self._apply(
                        body=body,
                        state="closed",
                        labels=[{"name": "needs-template"}],
                        closed_by={"login": "someone"},
                    ),
                    [],
                )


class LabelSpecTests(unittest.TestCase):
    def test_reads_color_and_description_from_labels_yml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            labels_file = Path(tmp) / "labels.yml"
            labels_file.write_text(
                '- {name: "study", color: "1d76db", description: "Study"}\n'
                '- {name: "needs-template", color: "d93f0b", '
                'description: "Issue does not follow one of the issue forms"}\n',
                encoding="utf-8",
            )
            self.assertEqual(
                issue_template.label_spec(labels_file),
                ("d93f0b", "Issue does not follow one of the issue forms"),
            )

    def test_defaults_when_missing_or_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            labels_file = Path(tmp) / "labels.yml"
            labels_file.write_text(
                '- {name: "study", color: "1d76db", description: "Study"}\n',
                encoding="utf-8",
            )
            self.assertEqual(
                issue_template.label_spec(labels_file),
                (issue_template._DEFAULT_LABEL_COLOR, issue_template._DEFAULT_LABEL_DESCRIPTION),
            )
            labels_file.write_text("not: [valid\n", encoding="utf-8")
            self.assertEqual(
                issue_template.label_spec(labels_file),
                (issue_template._DEFAULT_LABEL_COLOR, issue_template._DEFAULT_LABEL_DESCRIPTION),
            )
            self.assertEqual(
                issue_template.label_spec(Path(tmp) / "absent.yml"),
                (issue_template._DEFAULT_LABEL_COLOR, issue_template._DEFAULT_LABEL_DESCRIPTION),
            )


if __name__ == "__main__":
    unittest.main()
