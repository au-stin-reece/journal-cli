"""Settings, stored in ~/.config/journal/config.json, plus the first-run setup."""

from __future__ import annotations

import getpass
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from journal.providers import PROVIDERS, AIError, detect_provider, make_provider

DEFAULT_ENTRIES_DIR = "~/Documents/Journal"


def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(base).expanduser() / "journal" / "config.json"


@dataclass
class Config:
    provider: str
    api_key: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    reminders_list: Optional[str] = None
    entries_dir: str = DEFAULT_ENTRIES_DIR

    @property
    def resolved_model(self) -> str:
        override = os.environ.get("JOURNAL_MODEL")
        if override:
            return override
        if self.model:
            return self.model
        default = PROVIDERS[self.provider].default_model
        if default is None:
            raise AIError("No model is set. Run `journal setup` to choose one.")
        return default

    @property
    def entries_path(self) -> Path:
        return Path(self.entries_dir).expanduser()

    def provider_client(self):
        return make_provider(self.provider, self.api_key, self.resolved_model, self.base_url)


def load_config() -> Optional[Config]:
    """Load saved settings, or build them from an API key already in the environment."""
    path = config_path()
    if path.exists():
        data = json.loads(path.read_text())
        known = {k: v for k, v in data.items() if k in Config.__dataclass_fields__}
        return Config(**known)

    for provider in PROVIDERS.values():
        for var in provider.env_vars:
            if os.environ.get(var):
                return Config(provider=provider.id, api_key=os.environ[var])
    return None


def save_config(config: Config) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = {k: v for k, v in asdict(config).items() if v is not None}
    # Written with owner-only permissions, since it holds an API key.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.chmod(path, 0o600)
    return path


def _ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    return answer or (default or "")


def _choose_provider() -> str:
    choices = list(PROVIDERS.values())
    print("\nWhich provider is this key for?")
    for i, provider in enumerate(choices, 1):
        print(f"  {i}. {provider.name}")
    while True:
        answer = input("Number: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(choices):
            return choices[int(answer) - 1].id
        print(f"Please enter a number from 1 to {len(choices)}.")


def run_setup(existing: Optional[Config] = None) -> Config:
    """Interactive setup: paste a key, and journal works out the rest."""
    print("Let's get journal set up. This takes about 30 seconds.\n")
    print("Paste an API key from Anthropic, OpenAI, Google Gemini, or OpenRouter.")
    print("(Using a local model like Ollama, or another provider? Just press Enter.)")
    api_key = getpass.getpass("API key (hidden as you type): ").strip()

    base_url = None
    model = None
    if not api_key:
        provider_id = "custom"
    else:
        provider_id = detect_provider(api_key) or _choose_provider()

    info = PROVIDERS[provider_id]
    if provider_id == "custom":
        print("\nAny server that speaks the OpenAI Chat Completions API works.")
        base_url = _ask("Base URL", "http://localhost:11434/v1")
        model = _ask("Model name (for Ollama, something like llama3.2)")
        while not model:
            model = _ask("A model name is required")
        if not api_key:
            api_key = getpass.getpass("API key (press Enter if none): ").strip() or None
    else:
        print(f"\n✓ {info.name} key. Default model: {info.default_model}")
        chosen = _ask("Press Enter to use it, or type another model name", "")
        model = chosen or None

    config = Config(
        provider=provider_id,
        api_key=api_key,
        model=model,
        base_url=base_url,
        reminders_list=existing.reminders_list if existing else None,
        entries_dir=existing.entries_dir if existing else DEFAULT_ENTRIES_DIR,
    )

    print("\nChecking that it works...")
    try:
        config.provider_client().check()
        print("✓ Connected.")
    except AIError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        if input("Save these settings anyway? [y/N]: ").strip().lower() != "y":
            print("Nothing saved. Run `journal setup` to try again.")
            sys.exit(1)

    path = save_config(config)
    print(f"\nSaved to {path}")
    print(f"Your entries will be saved in {config.entries_path}\n")
    return config
