"""Add action items to Apple Reminders."""

from __future__ import annotations

import subprocess
import sys
from typing import Optional

from journal.ai import ActionItem

# Items arrive as script arguments (never pasted into the script text), so
# quotes or other characters in a journal entry can't break the AppleScript.
APPLESCRIPT = """
on run argv
    set listName to item 1 of argv
    tell application "Reminders"
        if listName is "" then
            set targetList to default list
        else
            set targetList to list listName
        end if
        repeat with i from 2 to (count of argv) by 2
            tell targetList to make new reminder with properties {name:(item i of argv), body:(item (i + 1) of argv)}
        end repeat
    end tell
end run
"""


class RemindersError(Exception):
    pass


def build_args(items: list[ActionItem], list_name: Optional[str]) -> list[str]:
    args = ["osascript", "-", list_name or ""]
    for item in items:
        args += [item.title, item.notes]
    return args


def add_reminders(items: list[ActionItem], list_name: Optional[str] = None) -> None:
    if sys.platform != "darwin":
        raise RemindersError("Apple Reminders is only available on macOS.")

    result = subprocess.run(
        build_args(items, list_name),
        input=APPLESCRIPT,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return

    err = result.stderr
    if "-1743" in err or "Not authorized" in err:
        raise RemindersError(
            "Your terminal isn't allowed to control Reminders yet. Open System Settings → "
            "Privacy & Security → Automation, turn on Reminders for your terminal app, then try again."
        )
    if "-1712" in err:
        # Usually the one-time permission dialog sat unanswered (it can open
        # behind other windows), or Reminders was slow to launch.
        raise RemindersError(
            "Reminders didn't respond in time. If macOS asked whether your terminal may control "
            "Reminders, click OK, then run `journal retry`."
        )
    if list_name and ("-1728" in err or "Can’t get list" in err or "Can't get list" in err):
        raise RemindersError(f"There's no Reminders list named {list_name!r}.")
    raise RemindersError(f"Couldn't add to Reminders: {err.strip()}")
