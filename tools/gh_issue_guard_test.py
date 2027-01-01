#!/usr/bin/env python3
"""Unit tests for tools/gh-issue-guard, run against a fake `gh`."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

GUARD = Path(__file__).resolve().parent / "gh-issue-guard"
FAKE_GH = """\
#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
arguments = sys.argv[1:]
if arguments[0] == "api":
    print(json.dumps({"created_at": os.environ["CREATED_AT"], "labels": []}))
elif arguments[:2] == ["repo", "view"]:
    print("human-in-command/odea")
else:
    body = next((Path(v).read_text() for k, v in zip(arguments, arguments[1:])
                 if k in ("-F", "--body-file") and Path(v).exists()), None)
    Path(os.environ["CALLS"]).write_text(json.dumps([arguments, body]))
"""
COMPLETE = """\
### Summary

- **What happens:** the list loses its numbers
- **For whom:** everyone
- **What changes:** one list with its numbers

### Does it change a screen?

{screen}

### Problem or need

a

### Proposed behavior

b

### Acceptance criteria

c

### Who raised this?

An agent

### Checks

- [x] d
"""


class GuardTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in ("guard", "real"):
            (self.root / name).mkdir()
        (self.root / "guard" / "gh").symlink_to(GUARD)
        fake = self.root / "real" / "gh"
        fake.write_text(FAKE_GH, encoding="utf-8")
        fake.chmod(0o755)
        self.calls = self.root / "calls.json"

    def _run(
        self, *arguments: str, stdin: str = "", created_at: str = "2027-02-01T00:00:00Z"
    ) -> int:
        self.calls.unlink(missing_ok=True)
        path = f"{self.root / 'guard'}:{self.root / 'real'}:{os.environ['PATH']}"
        result = subprocess.run(
            ["gh", *arguments],
            input=stdin,
            text=True,
            capture_output=True,
            check=False,
            env=os.environ
            | {"PATH": path, "CALLS": str(self.calls), "CREATED_AT": created_at},
        )
        self.errors = result.stderr
        return result.returncode

    def _forwarded(self) -> list:
        return json.loads(self.calls.read_text(encoding="utf-8"))

    def test_an_incomplete_issue_is_never_created(self) -> None:
        for arguments in (
            ("issue", "create", "-t", "a", "-b", "text"),
            ("issue", "create", "--title", "a", "--body=text", "-R", "human-in-command/visum"),
            ("issue", "create", "--title", "a"),
            ("issue", "new", "-t", "a", "-b", COMPLETE.format(screen="Yes")),
            ("issue", "edit", "12", "-b", "text"),
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(self._run(*arguments), 3)
                self.assertFalse(self.calls.exists())
                self.assertIn("### Summary", self.errors)

    def test_a_complete_issue_reaches_gh_unchanged(self) -> None:
        reason = COMPLETE.format(screen="No\n\nNo example: this is a study")
        picture = ("--attach", "a.png#the list")
        for arguments in (
            ("issue", "create", "-t", "a", "-b", reason),
            ("issue", "create", "-t", "a", "-b", COMPLETE.format(screen="Yes"), *picture),
            ("issue", "create", "-t", "a", "-b", "goal", "-l", "epic"),
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(self._run(*arguments), 0, self.errors)
                self.assertEqual(self._forwarded()[0], list(arguments))

    def test_a_body_from_standard_input_is_passed_on(self) -> None:
        body = COMPLETE.format(screen="No\n\nNo example: this is a study")
        self.assertEqual(self._run("issue", "create", "-t", "a", "-F", "-", stdin=body), 0)
        self.assertEqual(self._forwarded()[1], body)

    def test_everything_else_goes_through(self) -> None:
        for arguments in (
            ("pr", "create", "-b", "text"),
            ("issue", "list"),
            ("issue", "edit", "12", "--add-label", "bug"),
            ("issue", "create", "-t", "a", "-b", "text", "-R", "someone/else"),
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(self._run(*arguments), 0)
                self.assertEqual(self._forwarded()[0], list(arguments))

    def test_an_older_issue_can_still_be_edited(self) -> None:
        code = self._run(
            "issue", "edit", "12", "-b", COMPLETE.split("### Problem")[1],
            created_at="2026-11-01T00:00:00Z",
        )
        self.assertEqual(code, 3)
        body = "### Problem" + COMPLETE.split("### Problem")[1]
        code = self._run(
            "issue", "edit", "12", "-b", body, created_at="2026-11-01T00:00:00Z"
        )
        self.assertEqual(code, 0, self.errors)

    def test_a_guard_that_fails_lets_gh_answer(self) -> None:
        self.assertEqual(self._run("issue", "create", "-F", "absent.md", "-t", "a"), 0)
        self.assertIn("not checked", self.errors)


if __name__ == "__main__":
    unittest.main()
