"""Extract action items from journal entries using Claude API."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass

import anthropic
from dotenv import load_dotenv

MODEL = "claude-sonnet-4-5-20250929"


@dataclass
class ActionItem:
    title: str
    notes: str


EXTRACTION_SYSTEM_PROMPT = """\
You are an executive assistant reading someone's morning journal entry. \
Your job is to extract concrete, actionable tasks from the entry.

Rules:
- Only extract items that represent a clear action the person intends to take.
- Each task title must start with a verb (e.g., "Schedule", "Email", "Buy", "Review", "Call").
- Task titles should be specific enough to act on without re-reading the journal. \
  BAD: "Deal with the project" GOOD: "Send project proposal draft to Maria by Thursday"
- Do NOT extract vague reflections, feelings, observations, or aspirations. \
  "I should be more organized" is NOT a task. "Set up a weekly planning session every Sunday at 5pm" IS.
- Do NOT extract tasks the person says they already completed.
- If the journal mentions a person by name, include that name in the task title.
- If the journal mentions a deadline or timeframe, include it in the task title.
- The notes field should contain the relevant sentence or context from the journal, quoted directly. 1-2 sentences max.
- Return between 0 and 10 items. If the entry contains no actionable items, return an empty array.\
"""

REFINEMENT_SYSTEM_PROMPT = """\
You are helping someone refine a list of action items extracted from their morning journal. \
They will give you the current list and their feedback. Apply their feedback and return the updated list.

Rules:
- Apply the user's feedback exactly as requested (remove items, edit titles, combine items, add items, etc.)
- Keep task titles starting with a verb and specific enough to act on.
- Preserve the notes field unless the user asks to change it.
- Return the full updated list, not just the changed items.\
"""

ACTION_ITEMS_SCHEMA = {
    "type": "object",
    "properties": {
        "action_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                    },
                    "notes": {
                        "type": "string",
                    },
                },
                "required": ["title", "notes"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["action_items"],
    "additionalProperties": False,
}


def _get_client() -> anthropic.Anthropic:
    load_dotenv()
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY not set. Add it to .env or export it.", file=sys.stderr)
        sys.exit(1)
    return anthropic.Anthropic(api_key=api_key)


def _parse_action_items(response) -> list[ActionItem]:
    result = json.loads(response.content[0].text)
    return [ActionItem(title=item["title"], notes=item["notes"]) for item in result["action_items"]]


def extract_action_items(journal_text: str) -> list[ActionItem]:
    """Send journal text to Claude and extract structured action items."""
    client = _get_client()
    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=EXTRACTION_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Here is my journal entry for today:\n\n{journal_text}"}],
        output_config={
            "format": {
                "type": "json_schema",
                "schema": ACTION_ITEMS_SCHEMA,
            }
        },
    )
    return _parse_action_items(response)


def refine_action_items(
    current_items: list[ActionItem],
    feedback: str,
    journal_text: str,
) -> list[ActionItem]:
    """Revise action items based on natural language feedback."""
    client = _get_client()

    current_list = json.dumps(
        [{"title": item.title, "notes": item.notes} for item in current_items],
        indent=2,
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=REFINEMENT_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Original journal entry:\n\n{journal_text}\n\n"
                    f"Current action items:\n{current_list}\n\n"
                    f"My feedback: {feedback}"
                ),
            }
        ],
        output_config={
            "format": {
                "type": "json_schema",
                "schema": ACTION_ITEMS_SCHEMA,
            }
        },
    )
    return _parse_action_items(response)
