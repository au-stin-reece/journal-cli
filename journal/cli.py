"""Main entry point for the journal CLI."""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import Optional

from journal import __version__
from journal.ai import ActionItem, extract_action_items, refine_action_items
from journal.config import Config, config_path, load_config, run_setup
from journal.providers import AIError
from journal.reminders import RemindersError, add_reminders
from journal.storage import entry_path, save_entry


def _editor_command() -> list[str]:
    """The user's editor, split so values like "code --wait" work."""
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if editor:
        return shlex.split(editor)
    for fallback in ("nano", "vim", "vi"):
        if shutil.which(fallback):
            return [fallback]
    return ["vi"]


def open_editor() -> Optional[str]:
    """Open the user's editor for writing. Returns the text, or None if empty."""
    with tempfile.NamedTemporaryFile(suffix=".md", prefix="journal-", mode="w", delete=False) as f:
        temp_path = f.name

    command = _editor_command()
    if os.path.basename(command[0]) in ("nano", "pico"):
        # nano's on-screen "^X Exit" is easy to misread, so spell it out first.
        print("Your entry opens in nano. Write as much as you like.")
        print("When you're done: hold Control and press X, then press Y, then Return.\n")
        try:
            input("Press Return to start writing...")
        except EOFError:
            pass
    try:
        try:
            result = subprocess.run([*command, temp_path])
        except FileNotFoundError:
            print(f"Couldn't find your editor ({command[0]}). Set $EDITOR, e.g. export EDITOR=nano", file=sys.stderr)
            return None
        if result.returncode != 0:
            print(f"Editor exited with code {result.returncode}", file=sys.stderr)
            return None
        with open(temp_path) as f:
            content = f.read().strip()
        return content or None
    finally:
        try:
            os.unlink(temp_path)
        except OSError:
            pass


def display_action_items(items: list[ActionItem]) -> None:
    print()
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item.title}")
        if item.notes:
            print(f"     {item.notes}")
    print()


def review_loop(provider, items: list[ActionItem], journal_text: str) -> list[ActionItem]:
    """
    Show the items and let the user confirm, skip, or describe changes in
    plain language ("drop the second one", "make #3 due Friday").
    """
    current = list(items)
    while True:
        display_action_items(current)
        if not current:
            print("  No action items left.")
            return []

        print("Enter: add to Reminders   s: skip   or describe what to change")
        try:
            user_input = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return []

        if user_input == "":
            return current
        if user_input.lower() in ("s", "skip", "q", "quit"):
            return []

        print("\nRevising...")
        try:
            current = refine_action_items(provider, current, user_input, journal_text)
        except AIError as e:
            print(f"{e}\nKeeping the current list. Try again, or press Enter to confirm.", file=sys.stderr)


def _confirm(question: str) -> bool:
    try:
        answer = input(f"{question} [Y/n]: ").strip().lower()
    except EOFError:
        return False
    return answer in ("", "y", "yes")


def find_items(config: Config, content: str):
    """Ask the AI for action items, offering to retry if the service is busy.

    Returns (provider, items), or None if it gave up.
    """
    while True:
        print("\nLooking for action items...")
        try:
            provider = config.provider_client()
            return provider, extract_action_items(provider, content)
        except AIError as e:
            print(f"\n{e}", file=sys.stderr)
            if e.retryable and _confirm("Try again?"):
                continue
            print("Your entry is saved. Run `journal retry` to find its action items later.")
            return None


def write_entry(config: Config) -> None:
    print("Good morning! Opening your journal...\n")

    content = open_editor()
    if not content:
        print("Empty entry. Nothing saved.")
        return

    path = save_entry(content, config.entries_path)
    print(f"Saved to {path}")
    process_entry(config, content)


def retry_today(config: Config) -> None:
    path = entry_path(config.entries_path)
    if not path.exists():
        print("No entry for today yet. Run `journal` to write one.")
        return
    print(f"Using {path}")
    process_entry(config, path.read_text().strip())


def process_entry(config: Config, content: str) -> None:
    found = find_items(config, content)
    if found is None:
        sys.exit(1)
    provider, items = found

    if not items:
        print("\nNo action items in today's entry. Have a great day!")
        return

    confirmed = review_loop(provider, items, content)
    if not confirmed:
        print("\nNothing added to Reminders. Have a great day!")
        return

    try:
        add_reminders(confirmed, config.reminders_list)
    except RemindersError as e:
        print(f"\n{e}", file=sys.stderr)
        sys.exit(1)

    where = f"your {config.reminders_list!r} list" if config.reminders_list else "Reminders"
    noun = "reminder" if len(confirmed) == 1 else "reminders"
    print(f"\n✓ Added {len(confirmed)} {noun} to {where}. Have a great day!")


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        prog="journal",
        description="Write a morning journal entry. AI pulls out your to-dos and adds them to Apple Reminders.",
    )
    parser.add_argument("--version", action="version", version=f"journal-cli {__version__}")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("setup", help="choose your AI provider and API key")
    sub.add_parser("config", help="show where your settings and entries live")
    sub.add_parser("retry", help="find action items in today's saved entry again")
    args = parser.parse_args(argv)

    try:
        if args.command == "setup":
            run_setup(load_config())
            return

        config = load_config()
        if args.command == "config":
            print(f"Settings: {config_path()}")
            if config:
                print(f"Provider: {config.provider}")
                print(f"Model:    {config.model or os.environ.get('JOURNAL_MODEL') or '(default)'}")
                print(f"Entries:  {config.entries_path}")
                print(f"Reminders list: {config.reminders_list or '(default list)'}")
            else:
                print("Not set up yet. Run `journal setup`.")
            return

        if config is None:
            config = run_setup()
        if args.command == "retry":
            retry_today(config)
        else:
            write_entry(config)
    except KeyboardInterrupt:
        print()
        sys.exit(130)


if __name__ == "__main__":
    main()
