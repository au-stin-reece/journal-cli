"""Main entry point for the journal CLI."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

from journal.ai import extract_action_items, refine_action_items, ActionItem
from journal.storage import save_entry
from journal.things import send_to_things


def open_editor() -> str | None:
    """Open $EDITOR for journal writing. Returns content or None if empty."""
    editor = os.environ.get("EDITOR", "nano")

    with tempfile.NamedTemporaryFile(suffix=".md", prefix="journal-", mode="w", delete=False) as f:
        temp_path = f.name

    try:
        result = subprocess.run([editor, temp_path])
        if result.returncode != 0:
            print(f"Editor exited with code {result.returncode}", file=sys.stderr)
            return None

        with open(temp_path) as f:
            content = f.read().strip()

        return content if content else None
    finally:
        try:
            os.unlink(temp_path)
        except OSError:
            pass


def display_action_items(items: list[ActionItem]) -> None:
    """Print action items with numbered indices."""
    print()
    print("=" * 50)
    print("  Action Items")
    print("=" * 50)
    for i, item in enumerate(items, 1):
        print(f"\n  {i}. {item.title}")
        print(f"     {item.notes}")
    print()


def review_loop(items: list[ActionItem], journal_text: str) -> list[ActionItem]:
    """
    Natural language review loop. The user can type feedback to revise
    the list, press Enter to confirm, or 's' to skip.
    """
    current = list(items)

    while True:
        display_action_items(current)

        if not current:
            print("  No action items remaining.")
            return []

        print("[Enter] send to Things  |  [s] skip  |  or type feedback to revise")
        try:
            user_input = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return []

        if user_input == "":
            return current
        if user_input.lower() == "s":
            return []

        # Natural language refinement
        print("\nRevising...")
        try:
            current = refine_action_items(current, user_input, journal_text)
        except Exception as e:
            print(f"Error revising: {e}", file=sys.stderr)
            print("Keeping current list. Try again or press Enter to confirm.")


def main() -> None:
    """Main entry point for the journal CLI."""
    print("Good morning! Opening your journal...\n")

    content = open_editor()
    if not content:
        print("Empty entry. Nothing to save.")
        sys.exit(0)

    path = save_entry(content)
    print(f"Entry saved to {path}")

    print("\nExtracting action items...")
    try:
        items = extract_action_items(content)
    except Exception as e:
        print(f"\nError extracting action items: {e}", file=sys.stderr)
        print("Your journal entry was saved successfully.")
        sys.exit(1)

    if not items:
        print("\nNo action items found in your entry. Have a great day!")
        sys.exit(0)

    confirmed = review_loop(items, content)

    if confirmed:
        print(f"\nSending {len(confirmed)} item(s) to Things 3...")
        send_to_things(confirmed)
        print("Done! Items added to your Things inbox.")
    else:
        print("\nNo items sent to Things 3.")

    print("\nHave a great day!")


if __name__ == "__main__":
    main()
