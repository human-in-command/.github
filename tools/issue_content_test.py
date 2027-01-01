#!/usr/bin/env python3
"""Unit tests for tools/issue_content.py."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import issue_content  # noqa: E402

SUMMARY = """\
### Summary

- **What happens:** the list loses its numbers.
- **For whom:** everyone.
- **What changes:** one list, with its numbers.
"""


def _body(screen: str, rest: str = "", summary: str = SUMMARY) -> str:
    return f"{summary}\n### Does it change a screen?\n\n{screen}\n\n### Details\n\n{rest}\n"


class BlockingTests(unittest.TestCase):
    def _accepts(self, *bodies: str) -> None:
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(issue_content.blocking_problems(body), ())

    def _refuses(self, *bodies: str) -> None:
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(len(issue_content.blocking_problems(body)), 1)

    def test_screen_needs_a_picture_or_a_reason(self) -> None:
        self._accepts(
            _body("Yes", "![the list](https://example.org/a.png)"),
            _body("Yes", '<img width="400" src="https://example.org/a.png">'),
            _body("Yes", "No image: the screen does not exist yet"),
            _body("Yes", "- **No image:** the screen does not exist yet"),
        )
        self._refuses(
            _body("Yes"),
            _body("Yes", "![the list](images/a.png)"),
            _body("Yes", "```\n![the list](https://example.org/a.png)\n```"),
            _body("Yes", "No image: none"),
        )

    def test_no_screen_needs_an_example_or_a_reason(self) -> None:
        self._accepts(
            _body("No", "```sh\nvisum welcome\n```"),
            _body("No", "~~~\nbefore\n~~~"),
            _body("No", "No example: this is a study"),
        )
        self._refuses(_body("No"), _body("No", "```\n\n```"), _body("No", "No example:"))

    def test_screen_answer(self) -> None:
        self._refuses(_body(""), _body("Maybe"), _body("_No response_"))

    def test_summary_lines(self) -> None:
        example = "```\nx\n```"
        self._accepts(
            _body("No", example, SUMMARY.replace("**", "")),
            _body("No", example, SUMMARY.replace(":** the", ":**\n  the")),
            _body("No", example, SUMMARY.replace("\n", "\r\n")),
        )
        self._refuses(
            _body("No", example, SUMMARY.replace("everyone.", "")),
            _body("No", example, SUMMARY.replace("everyone.", "…")),
            _body("No", example, SUMMARY.replace("everyone.", "<!-- who -->")),
            _body("No", example, SUMMARY.replace("one list, with its numbers.", "TBD")),
            _body("No", example, SUMMARY.replace("- **For whom:** everyone.\n", "")),
        )

    def test_absent_sections_are_left_to_the_caller(self) -> None:
        self._accepts("", "### Problem or need\n\ntext\n")


class AdviceTests(unittest.TestCase):
    def test_bare_numbers(self) -> None:
        for body, expected in (
            ("Blocked by: #12, #13.", 1),
            ("#12", 1),
            ("- Blocked by #12", 0),
            ("The values are English (#12).", 0),
            ("```\n#12\n```", 0),
        ):
            with self.subTest(body=body):
                self.assertEqual(len(issue_content.advice("", body, [])), expected)

    def test_internal_words_in_the_title(self) -> None:
        self.assertEqual(len(issue_content.advice("fix: the Crew is lost", "", ["crew"])), 1)
        self.assertEqual(issue_content.advice("fix: the screwdriver", "", ["crew"]), ())


if __name__ == "__main__":
    unittest.main()
