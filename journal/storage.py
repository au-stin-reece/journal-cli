"""Save journal entries as date-named markdown files."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Optional


def save_entry(content: str, entries_dir: Path, entry_date: Optional[date] = None) -> Path:
    """
    Save journal content to a date-named markdown file in entries_dir.
    If an entry already exists for this date, append with a separator.
    Returns the path to the saved file.
    """
    entries_dir.mkdir(parents=True, exist_ok=True)
    entry_date = entry_date or date.today()
    path = entries_dir / f"{entry_date.isoformat()}.md"
    if path.exists():
        content = path.read_text().rstrip() + "\n\n---\n\n" + content
    path.write_text(content + "\n")
    return path
