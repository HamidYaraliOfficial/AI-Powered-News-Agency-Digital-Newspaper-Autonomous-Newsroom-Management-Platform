#!/usr/bin/env python3
"""Generate or verify the README progress banner from docs/ROADMAP.md."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROADMAP = ROOT / "docs" / "ROADMAP.md"
README = ROOT / "README.md"
START = "<!-- PROJECT-PROGRESS:START -->"
END = "<!-- PROJECT-PROGRESS:END -->"
CHECKBOX = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+", re.MULTILINE)
BLOCK = re.compile(re.escape(START) + r"[\s\S]*?" + re.escape(END) + r"\s*")


def calculate_progress(roadmap_text: str) -> tuple[int, int, int]:
    heading = re.search(r"^## Phases\\s*$", roadmap_text, flags=re.MULTILINE)
    if heading is None:
        raise ValueError("ROADMAP.md does not contain an actual '## Phases' heading")
    phase_ledger = roadmap_text[heading.end():]
    matches = CHECKBOX.findall(phase_ledger)
    total = len(matches)
    if total == 0:
        raise ValueError("No acceptance checklist items were found after '## Phases'")
    completed = sum(1 for state in matches if state.lower() == "x")
    percent = (completed * 100 + total // 2) // total
    return completed, total, percent


def render_progress(completed: int, total: int, percent: int) -> str:
    width = 20
    filled = (percent * width + 50) // 100
    bar = "█" * filled + "░" * (width - filled)
    return (
        f"{START}\n"
        f'<div align="center">\n\n'
        f"**پیشرفت کل پروژه: {percent}%**\n\n"
        f"`[{bar}] {completed}/{total} معیار پذیرش نقشهٔ راه`\n\n"
        f"</div>\n\n"
        f"> این درصد نسبت معیارهای چک‌لیست‌شده به کل معیارهای نقشهٔ راه است؛ "
        f"به‌تنهایی به معنی آماده‌بودن برای استقرار یا تأیید امنیتی نیست.\n\n"
        f"{END}"
    )


def update_readme(readme_text: str, block: str) -> str:
    if BLOCK.search(readme_text):
        return BLOCK.sub(block + "\n\n", readme_text, count=1)
    return block + "\n\n" + readme_text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if README progress is stale")
    args = parser.parse_args()

    try:
        roadmap_text = ROADMAP.read_text(encoding="utf-8")
        readme_text = README.read_text(encoding="utf-8")
        completed, total, percent = calculate_progress(roadmap_text)
        expected = update_readme(readme_text, render_progress(completed, total, percent))
    except (OSError, ValueError) as exc:
        print(f"progress: {exc}", file=sys.stderr)
        return 2

    if args.check:
        if expected != readme_text:
            print("README progress banner is stale; run: python scripts/update_progress.py", file=sys.stderr)
            return 1
        print(f"README progress verified: {percent}% ({completed}/{total})")
        return 0

    if expected != readme_text:
        README.write_text(expected, encoding="utf-8")
        print(f"README updated: {percent}% ({completed}/{total})")
    else:
        print(f"README already current: {percent}% ({completed}/{total})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
