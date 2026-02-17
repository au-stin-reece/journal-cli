"""Send action items to Things 3 inbox via macOS URL scheme."""

from __future__ import annotations

import subprocess
import sys
from urllib.parse import quote

from journal.ai import ActionItem


def send_to_things(items: list[ActionItem]) -> None:
    """Send a list of action items to Things 3 inbox."""
    if sys.platform != "darwin":
        print("Warning: Things 3 integration is only available on macOS.", file=sys.stderr)
        return

    for item in items:
        title = quote(item.title, safe="")
        notes = quote(item.notes, safe="")
        url = f"things:///add?title={title}&notes={notes}"
        try:
            subprocess.run(["open", url], check=True, capture_output=True)
        except subprocess.CalledProcessError as e:
            print(f"Warning: Failed to send to Things 3: {item.title}", file=sys.stderr)
            if e.stderr:
                print(f"  {e.stderr.decode()}", file=sys.stderr)
