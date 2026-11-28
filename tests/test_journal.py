import json
import stat
from datetime import date
from types import SimpleNamespace

import httpx2 as httpx
import pytest

from journal.ai import ActionItem, extract_action_items
from journal.config import Config, config_path, load_config, save_config
from journal.providers import (
    AIError,
    AnthropicProvider,
    OpenAICompatibleProvider,
    detect_provider,
    parse_json,
)
from journal.reminders import build_args
from journal.storage import save_entry

ITEMS_JSON = {"action_items": [{"title": "Email Maria the draft", "notes": "I need to email Maria."}]}
KEY_VARS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY", "JOURNAL_MODEL"]


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    for var in KEY_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.mark.parametrize(
    "key, provider",
    [
        ("sk-ant-api03-abc", "anthropic"),
        ("sk-or-v1-abc", "openrouter"),
        ("AIzaSyAbc", "gemini"),
        ("sk-proj-abc", "openai"),
        ("sk-abc", "openai"),
        ("  sk-ant-abc  ", "anthropic"),
        ("gsk_abc", None),
    ],
)
def test_detect_provider(key, provider):
    assert detect_provider(key) == provider


@pytest.mark.parametrize(
    "text",
    [
        json.dumps(ITEMS_JSON),
        "```json\n" + json.dumps(ITEMS_JSON) + "\n```",
        "Sure! Here you go:\n" + json.dumps(ITEMS_JSON) + "\nHope that helps.",
    ],
)
def test_parse_json(text):
    assert parse_json(text) == ITEMS_JSON


def test_parse_json_rejects_garbage():
    with pytest.raises(AIError):
        parse_json("no json here")


def test_save_entry_appends_same_day(tmp_path):
    day = date(2026, 1, 15)
    save_entry("first", tmp_path / "entries", day)
    path = save_entry("second", tmp_path / "entries", day)
    assert path.name == "2026-01-15.md"
    assert path.read_text() == "first\n\n---\n\nsecond\n"


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaTest")
    config = load_config()
    assert config.provider == "gemini"
    assert config.resolved_model == "gemini-4-hydrogen"


def test_no_config():
    assert load_config() is None


def test_saved_config_is_private_and_round_trips(monkeypatch):
    path = save_config(Config(provider="anthropic", api_key="sk-ant-x", reminders_list="Today"))
    assert path == config_path()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    loaded = load_config()
    assert loaded.api_key == "sk-ant-x"
    assert loaded.reminders_list == "Today"
    assert loaded.resolved_model == "claude-opus-5-5"
    monkeypatch.setenv("JOURNAL_MODEL", "claude-sonnet-5-5")
    assert loaded.resolved_model == "claude-sonnet-5-5"


def test_custom_provider_needs_a_model():
    with pytest.raises(AIError):
        Config(provider="custom").resolved_model


def test_reminders_args_keep_text_out_of_the_script():
    items = [ActionItem('Call "Bob"', "notes 1"), ActionItem("Buy milk", "")]
    assert build_args(items, None) == ["osascript", "-", "", 'Call "Bob"', "notes 1", "Buy milk", ""]
    assert build_args(items, "Work")[2] == "Work"


class FakeProvider:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def complete_json(self, system, prompt, schema):
        self.calls.append(prompt)
        return self.result


def test_extract_skips_blank_titles():
    provider = FakeProvider({"action_items": [{"title": "Buy milk", "notes": ""}, {"title": "  ", "notes": "x"}]})
    items = extract_action_items(provider, "I need milk")
    assert items == [ActionItem("Buy milk", "")]
    assert "I need milk" in provider.calls[0]


def _bad_request(module):
    response = httpx.Response(400, request=httpx.Request("POST", "https://example.test"))
    return module.BadRequestError("unsupported", response=response, body=None)


def test_openai_falls_back_when_json_schema_unsupported():
    provider = OpenAICompatibleProvider("key", "some-model", "http://localhost:11434/v1")
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        if "response_format" in kwargs:
            raise _bad_request(provider._openai)
        message = SimpleNamespace(content="```json\n" + json.dumps(ITEMS_JSON) + "\n```", refusal=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    provider.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert provider.complete_json("system", "prompt", {"type": "object"}) == ITEMS_JSON
    assert len(calls) == 2
    assert "JSON schema" in calls[1]["messages"][0]["content"]


def _anthropic_response(stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=json.dumps(ITEMS_JSON)),
        ],
    )


def test_anthropic_reads_text_after_thinking_block():
    provider = AnthropicProvider("sk-ant-x", "claude-opus-5-5")
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return _anthropic_response()

    provider.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    assert provider.complete_json("system", "prompt", {"type": "object"}) == ITEMS_JSON
    assert sent["fallbacks"] == "default"
    assert sent["output_config"]["effort"] == "low"


def test_anthropic_retries_without_extras_for_older_models():
    provider = AnthropicProvider("sk-ant-x", "claude-haiku-4-5")
    plain = {}

    def beta_create(**kwargs):
        raise _bad_request(provider._anthropic)

    def create(**kwargs):
        plain.update(kwargs)
        return _anthropic_response()

    provider.client = SimpleNamespace(
        beta=SimpleNamespace(messages=SimpleNamespace(create=beta_create)),
        messages=SimpleNamespace(create=create),
    )
    assert provider.complete_json("system", "prompt", {"type": "object"}) == ITEMS_JSON
    assert "effort" not in plain["output_config"] and "fallbacks" not in plain


def test_anthropic_refusal_is_reported():
    provider = AnthropicProvider("sk-ant-x", "claude-opus-5-5")
    provider.client = SimpleNamespace(
        beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **k: _anthropic_response("refusal")))
    )
    with pytest.raises(AIError, match="declined"):
        provider.complete_json("system", "prompt", {})
