"""Unit tests for tools/commit_hygiene.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tools.commit_hygiene as ch


class FindForbiddenTrailersTest(unittest.TestCase):
    def test_clean_message(self) -> None:
        msg = "feat: add reusable check\n\nNo forbidden trailers here.\n"
        self.assertEqual(ch.find_forbidden_trailers(msg), [])

    def test_detects_case_insensitive_and_indented(self) -> None:
        msg = (
            "fix: something\n\n"
            "Co-Authored-By: Bot <bot@example.invalid>\n"
            "  co-authored-by: Another <other@example.invalid>\n"
        )
        found = ch.find_forbidden_trailers(msg)
        self.assertEqual(len(found), 2)
        self.assertTrue(found[0].startswith("Co-Authored-By:"))
        self.assertTrue(found[1].startswith("co-authored-by:"))

    def test_ignores_inline_prose_mention(self) -> None:
        msg = "docs: explain why Co-Authored-By: trailers are rejected\n"
        self.assertEqual(ch.find_forbidden_trailers(msg), [])

    def test_handles_none_body(self) -> None:
        self.assertEqual(ch.find_forbidden_trailers(None), [])


class CheckPrDataTest(unittest.TestCase):
    def test_clean_pr(self) -> None:
        commits = [{"sha": "abc1234567890", "commit": {"message": "docs: clean\n"}}]
        self.assertEqual(ch.check_pr_data("Summary of change", commits), [])

    def test_flags_pr_body_and_commit(self) -> None:
        commits = [
            {
                "sha": "deadbeef123456",
                "commit": {"message": "feat: x\n\nCo-authored-by: A <a@b.invalid>\n"},
            }
        ]
        violations = ch.check_pr_data("Body\n\nCo-Authored-By: B <b@c.invalid>", commits)
        self.assertEqual(len(violations), 2)
        self.assertIn("PR body", violations[0])
        self.assertIn("deadbeef1234", violations[1])


class CliTest(unittest.TestCase):
    def test_check_message_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp) / "clean.txt"
            clean.write_text("chore: clean commit\n", encoding="utf-8")
            self.assertEqual(ch.main(["check-message", str(clean)]), 0)

            bad = Path(tmp) / "bad.txt"
            bad.write_text(
                "chore: bad\n\nCo-Authored-By: X <x@example.invalid>\n",
                encoding="utf-8",
            )
            self.assertEqual(ch.main(["check-message", str(bad)]), 1)

    def test_run_check_pr_paginates(self) -> None:
        responses = [
            ({"body": "Clean PR body"}, None),
            (
                [{"sha": "111111111111", "commit": {"message": "feat: one\n"}}],
                '<https://api.github.com/page2>; rel="next"',
            ),
            (
                [{"sha": "222222222222", "commit": {"message": "feat: two\n"}}],
                None,
            ),
        ]
        with mock.patch.object(ch, "_github_get", side_effect=responses):
            self.assertEqual(ch.run_check_pr("human-in-command/.github", 42, "tok"), 0)


if __name__ == "__main__":
    unittest.main()
