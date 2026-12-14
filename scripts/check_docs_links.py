"""Validate relative links (and heading anchors) in Markdown files.

Usage::

    python scripts/check_docs_links.py
    python scripts/check_docs_links.py docs README.md CONTRIBUTING.md

Only internal links are checked. External URLs, mail links and pure anchors
inside the same file are skipped, except that a same-file anchor must exist.
Exit code 1 means at least one link is broken.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE = re.compile(r"`[^`]*`")
HEADING = re.compile(r"^#{1,6}\s+(.*)$", re.MULTILINE)


def slugify(heading: str) -> str:
    text = heading.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s+", "-", text)
    return text.strip("-")


def anchors(text: str) -> set[str]:
    return {slugify(match) for match in HEADING.findall(text)}


def links(text: str) -> list[str]:
    stripped = FENCE.sub("", text)
    stripped = INLINE_CODE.sub("", stripped)
    return [target for target in LINK.findall(stripped) if not target.startswith("<")]


def main(argv: list[str]) -> int:
    root = Path(__file__).resolve().parents[1]
    targets = argv or ["README.md", "CONTRIBUTING.md", "docs"]
    files: list[Path] = []
    for target in targets:
        path = root / target
        if path.is_dir():
            files.extend(sorted(path.rglob("*.md")))
        elif path.suffix == ".md" and path.is_file():
            files.append(path)
        else:
            print(f"WARN  not found: {target}")

    problems: list[str] = []
    checked = 0
    for path in sorted(set(files)):
        text = path.read_text(encoding="utf-8", errors="replace")
        for target in links(text):
            if target.startswith(("http://", "https://", "mailto:", "tel:")):
                continue
            if target.startswith("#"):
                if target[1:] and target[1:] not in anchors(text):
                    problems.append(f"{path.relative_to(root)} -> {target} (missing anchor)")
                checked += 1
                continue
            file_part, _, fragment = target.partition("#")
            destination = (path.parent / file_part).resolve()
            checked += 1
            if not destination.exists():
                problems.append(f"{path.relative_to(root)} -> {target} (missing file)")
                continue
            if fragment and destination.suffix == ".md" and fragment not in anchors(
                destination.read_text(encoding="utf-8", errors="replace")
            ):
                problems.append(f"{path.relative_to(root)} -> {target} (missing anchor)")

    print(f"checked {checked} internal link(s) in {len(set(files))} file(s)")
    if problems:
        print(f"{len(problems)} broken link(s):")
        for problem in problems:
            print("  " + problem)
        return 1
    print("all internal links resolve")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
