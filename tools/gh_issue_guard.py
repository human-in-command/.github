"""Check an issue of the organization before `gh` creates or edits it.

Only the verdict stops the command. When the guard itself cannot work, it says
so and lets `gh` go on.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ORGANIZATION = "human-in-command"
REFUSED = 3
MODEL = """\
### Summary

- **What happens:** one sentence, for someone who has read nothing else
- **For whom:** who meets it
- **What changes:** what is different once it is done

### Does it change a screen?

Yes, then a picture (`--attach 'file.png#what it shows'`, invented data only) or `No image: <reason>`
No, then an example in a code block or `No example: <reason>`
"""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise ValueError(message)


def read_options(arguments: list[str]) -> tuple[argparse.Namespace, list[str]]:
    parser = _Parser(add_help=False, allow_abbrev=False)
    parser.add_argument("-R", "--repo", default="")
    parser.add_argument("-t", "--title", default="")
    parser.add_argument("-b", "--body")
    parser.add_argument("-F", "--body-file")
    parser.add_argument("-l", "--label", action="append", default=[])
    parser.add_argument("--add-label", action="append", default=[])
    parser.add_argument("--type", default="")
    parser.add_argument("--attach", action="append", default=[])
    parser.add_argument("-w", "--web", action="store_true")
    parser.add_argument("-h", "--help", action="store_true")
    for flag in ("-a", "-m", "-p", "-T"):
        parser.add_argument(flag)
    return parser.parse_known_args(arguments)


def _gh(real: str, *arguments: str) -> str:
    return subprocess.run(
        [real, *arguments], capture_output=True, text=True, check=True, timeout=20
    ).stdout.strip()


def repository(real: str, repo: str, rest: list[str]) -> str:
    for text in (repo, *rest):
        match = re.search(r"github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?(?:/|$)", text)
        if match:
            return match[1]
    given = repo or os.environ.get("GH_REPO", "")
    return given or _gh(real, "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner")


def verdict_lines(
    real: str, action: str, options: argparse.Namespace, rest: list[str], body: str
) -> list[str]:
    """What the issue lacks; empty when it may be published."""
    import issue_template

    labels = [name for given in options.label + options.add_label for name in given.split(",")]
    issue_type: str = options.type
    created_at: datetime | None = None
    numbers = re.findall(r"(?:^|/)(\d+)$", "\n".join(rest), re.MULTILINE)
    if action == "edit" and numbers:
        repo = repository(real, options.repo, rest)
        issue = json.loads(_gh(real, "api", f"repos/{repo}/issues/{numbers[0]}"))
        created_at = issue_template._creation_time(issue.get("created_at"))
        labels += issue_template._label_names(issue)
        issue_type = issue_type or issue_template._type_name(issue.get("type"))
    attached = "".join(
        f"\n![attached](https://github.com/attached/{index})"
        for index, _ in enumerate(options.attach)
    )
    forms = issue_template.load_forms(issue_template.DEFAULT_TEMPLATES_DIR)
    verdict = issue_template.evaluate_issue(
        body + attached, labels, issue_type, "User", forms, created_at
    )
    if verdict.exempt or verdict.compliant:
        return []
    return [f"the section ### {heading}" for heading in verdict.missing] + list(
        verdict.problems
    )


def main(arguments: list[str]) -> int:
    real = os.environ["GH_ISSUE_GUARD_REAL"]
    action = "edit" if arguments[1] == "edit" else "create"
    forwarded = arguments
    copied: Path | None = None
    lacks: list[str] = []
    try:
        options, rest = read_options(arguments[2:])
        has_body = options.body is not None or options.body_file is not None
        by_hand = options.web or options.help or (not has_body and sys.stdin.isatty())
        if options.body_file == "-":
            body = sys.stdin.read()
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", suffix=".md", delete=False
            ) as copy:
                copy.write(body)
            copied = Path(copy.name)
            forwarded = [
                re.sub(r"^(--body-file=|-F=?)?-$", lambda m: f"{m[1] or ''}{copied}", part)
                for part in arguments
            ]
        elif options.body_file is not None:
            body = Path(options.body_file).read_text(encoding="utf-8")
        else:
            body = options.body or ""
        concerned = not by_hand and (action == "create" or has_body)
        if concerned and repository(real, options.repo, rest).startswith(f"{ORGANIZATION}/"):
            lacks = verdict_lines(real, action, options, rest, body)
    except Exception as err:  # noqa: BLE001
        print(f"gh-issue-guard: not checked ({type(err).__name__}: {err})", file=sys.stderr)
    try:
        if lacks:
            print("REFUSED: nothing was published. To add to the issue:", file=sys.stderr)
            for line in lacks:
                print(f"  - {line}", file=sys.stderr)
            print(
                "\nStart the issue like this, then run the same command (`--type Bug` or "
                f"`--type Feature` chooses the form):\n\n{MODEL}",
                file=sys.stderr,
            )
            return REFUSED
        return subprocess.run([real, *forwarded], check=False).returncode
    finally:
        if copied is not None:
            copied.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
