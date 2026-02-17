"""Save and load journal entries as date-named markdown files."""

from __future__ import annotations

from datetime import date
from pathlib import Path


def get_entries_dir() -> Path:
    """Return the entries directory path, creating it if needed."""
    entries_dir = Path(__file__).resolve().parent.parent / "entries"
    entries_dir.mkdir(exist_ok=True)
    return entries_dir


def save_entry(content: str, entry_date: date | None = None) -> Path:
    """
    Save journal content to a date-named markdown file.
    If an entry already exists for this date, append with a separator.
    Returns the path to the saved file.
    """
    if entry_date is None:
        entry_date = date.today()
    path = get_entries_dir() / f"{entry_date.strftime('%Y-%m-%d')}.md"
    if path.exists():
        existing = path.read_text()
        content = existing + "\n\n---\n\n" + content
    path.write_text(content)
    return path
