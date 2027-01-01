"""What the sections of an issue must say, beyond being there.

Blocking rules see what is absent: an empty summary line, a screen without a
picture, a change without an example. They never judge the style, and a
one-line reason is always enough to go without a picture or an example.
Advice never blocks.
"""

from __future__ import annotations

import re

SUMMARY_HEADING = "Summary"
SCREEN_HEADING = "Does it change a screen?"
SUMMARY_LINES: dict[str, int] = {
    "What happens": 3,
    "For whom": 1,
    "What changes": 3,
}
NO_IMAGE = "No image"
NO_EXAMPLE = "No example"
MIN_REASON_WORDS = 3

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^###[ \t]+(.+?)[ \t]*$")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")
_PLACEHOLDERS = frozenset({"no response", "tbd", "todo", "n a"})
_IMAGE = re.compile(
    r"!\[[^\]]*\]\(\s*<?(https://[^\s)>]+)|<img\b[^>]*?\bsrc\s*=\s*[\"'](https://[^\"']+)",
    re.IGNORECASE,
)
_ISSUE_NUMBER = re.compile(r"(?<![\w&/])#\d+\b")
_LINK_WORDS = re.compile(
    r"\b(?:blocked|by|part|of|closes?|fix(?:es)?|refs?|see|also|and|or|after|depends|on)\b",
    re.IGNORECASE,
)
_LIST_ITEM = re.compile(r"^\s*[-*+]\s")


def words(text: str) -> list[str]:
    found: list[str] = _WORD.findall(text)
    return [] if " ".join(found).lower() in _PLACEHOLDERS else found


def split_code(body: str) -> tuple[list[str], bool]:
    """Lines outside code blocks, and whether a block holds something."""
    prose: list[str] = []
    fence = ""
    has_code = False
    for line in _HTML_COMMENT.sub("", body or "").splitlines():
        match = _FENCE.match(line)
        if fence:
            closes = (
                match is not None
                and match[1].startswith(fence)
                and not match[2].strip()
            )
            if closes:
                fence = ""
            elif line.strip():
                has_code = True
        elif match and not (match[1][0] == "`" and "`" in match[2]):
            fence = match[1]
        else:
            prose.append(line)
    return prose, has_code


def section(lines: list[str], heading: str) -> list[str]:
    """Lines under a `###` heading, up to the next one."""
    kept: list[str] = []
    inside = False
    for line in lines:
        match = _HEADING.match(line)
        if match:
            if inside:
                break
            inside = match[1].lower() == heading.lower()
        elif inside:
            kept.append(line)
    return kept


def _labelled_value(line: str, label: str) -> str | None:
    match = re.match(
        rf"^\s*(?:[-*+]\s+)?[*_]*{re.escape(label)}[*_]*\s*:[*_]*(.*)$",
        line,
        re.IGNORECASE,
    )
    return match[1] if match else None


def summary_values(lines: list[str]) -> dict[str, str]:
    """Each summary line with the text that continues it."""
    values: dict[str, str] = {}
    current: str | None = None
    for line in section(lines, SUMMARY_HEADING):
        for label in SUMMARY_LINES:
            value = _labelled_value(line, label)
            if value is not None:
                current = label
                values.setdefault(label, value)
                break
        else:
            if current is not None:
                values[current] += f" {line}"
    return values


def has_reason(lines: list[str], label: str) -> bool:
    return any(
        len(words(value)) >= MIN_REASON_WORDS
        for value in (_labelled_value(line, label) for line in lines)
        if value is not None
    )


def image_addresses(lines: list[str]) -> list[str]:
    return [
        markdown or html for markdown, html in _IMAGE.findall("\n".join(lines))
    ]


def blocking_problems(body: str) -> tuple[str, ...]:
    """What to add; the caller already reported the sections that are absent."""
    lines, has_code = split_code(body)
    headings = {
        match[1].lower() for match in (_HEADING.match(line) for line in lines) if match
    }
    problems: list[str] = []

    if SUMMARY_HEADING.lower() in headings:
        values = summary_values(lines)
        problems += [
            f"`{SUMMARY_HEADING}`: the line `{label}:` is missing or says too little"
            for label, minimum in SUMMARY_LINES.items()
            if len(words(values.get(label, ""))) < minimum
        ]

    if SCREEN_HEADING.lower() in headings:
        answer = words(" ".join(section(lines, SCREEN_HEADING)))
        choice = answer[0].lower() if answer else ""
        if choice not in {"yes", "no"}:
            problems.append(f"`{SCREEN_HEADING}`: answer `Yes` or `No`")
        elif choice == "yes":
            if not image_addresses(lines) and not has_reason(lines, NO_IMAGE):
                problems.append(
                    "a screen changes: add a picture with an `https://` address, "
                    f"or a line `{NO_IMAGE}: ` with the reason"
                )
        elif not has_code and not has_reason(lines, NO_EXAMPLE):
            problems.append(
                "no screen changes: add an example in a code block (a command and "
                f"its output, before and after), or a line `{NO_EXAMPLE}: ` with "
                "the reason"
            )
    return tuple(problems)


def advice(title: str, body: str, internal_words: list[str]) -> tuple[str, ...]:
    notes: list[str] = []
    lines, _ = split_code(body)
    for line in lines:
        numbers: list[str] = _ISSUE_NUMBER.findall(line)
        if not numbers or (len(numbers) == 1 and _LIST_ITEM.match(line)):
            continue
        rest = _LINK_WORDS.sub(" ", _ISSUE_NUMBER.sub(" ", line))
        if not words(rest):
            notes.append(f"say what {', '.join(numbers)} is about, or use one list item each")
    notes += [
        f"the title uses an internal word: `{word}`"
        for word in internal_words
        if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", title or "", re.IGNORECASE)
    ]
    return tuple(notes)
