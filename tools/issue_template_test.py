#!/usr/bin/env python3
"""Unit tests for tools/issue_template.py."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest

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
        for created_at in (self.SINCE, None):
            for body, issue_type in ((_bug_body(), "Bug"), (_feature_body(), "Task")):
                with self.subTest(created_at=created_at, issue_type=issue_type):
                    self.assertEqual(
                        self._missing(body, issue_type, created_at), (self.HEADING,)
                    )
                    complete = f"{body}\n### {self.HEADING}\n\nAn agent\n"
                    self.assertEqual(
                        self._missing(complete, issue_type, created_at), ()
                    )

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
            self.assertIn(f"- `### {heading}`", comment)
        self.assertIn("needs-template", comment)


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
