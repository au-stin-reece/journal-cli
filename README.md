# journal

A morning journaling CLI for macOS. Write freely in your editor. An AI model pulls out the things you said you'd do and adds them to Apple Reminders.

Works with whatever AI you already have a key for: Anthropic (Claude), OpenAI, Google Gemini, OpenRouter, or a local model through Ollama.

```
$ journal
Good morning! Opening your journal...

Saved to ~/Documents/Journal/2026-11-27.md

Looking for action items...

  1. Email Maria the proposal draft by Thursday
     I told Maria I'd send the draft by Thursday.
  2. Book a dentist appointment
     Need to finally book the dentist.

Enter: add to Reminders   s: skip   or describe what to change
> make the dentist one say next week

Revising...
```

## Install

You need macOS. Install [uv](https://docs.astral.sh/uv/) first, which installs journal and the Python it needs (skip this if you already have uv):

```bash
brew install uv
```

No Homebrew? Use `curl -LsSf https://astral.sh/uv/install.sh | sh` instead.

Then install journal:

```bash
uv tool install git+https://github.com/au-stin-reece/journal-cli
```

And run it:

```bash
journal
```

If your shell says `journal: command not found`, run `uv tool update-shell`, then open a new terminal window.

The first time, it asks for an API key, works out the provider from the key, and checks that the key works. That's the whole setup.

The first time items go to Reminders, macOS asks whether your terminal may control Reminders. Click **OK**.

## Getting an API key

Any one of these works:

| Provider | Get a key | Default model |
| --- | --- | --- |
| Anthropic | [console.anthropic.com](https://console.anthropic.com/settings/keys) | `claude-opus-5-5` |
| OpenAI | [platform.openai.com](https://platform.openai.com/api-keys) | `gpt-6.2-astra` |
| Google Gemini | [aistudio.google.com](https://aistudio.google.com/apikey) | `gemini-4-hydrogen` |
| OpenRouter | [openrouter.ai](https://openrouter.ai/keys) | `openrouter/auto` |
| Ollama, LM Studio, Groq, or any OpenAI-compatible API | Press Enter at the key prompt, then give the server's URL and a model name | (you choose) |

If one of `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` or `OPENROUTER_API_KEY` is already set in your shell, journal uses it and skips setup.

## Commands

| Command | What it does |
| --- | --- |
| `journal` | Write today's entry |
| `journal retry` | Find action items in today's saved entry again (for example, if the AI service was down) |
| `journal setup` | Change your API key, provider, or model |
| `journal config` | Show where your settings and entries live |

## Settings

Settings live in `~/.config/journal/config.json`, readable only by you. `journal setup` writes it, and you can also edit it by hand:

```json
{
  "provider": "anthropic",
  "api_key": "sk-ant-...",
  "model": "claude-sonnet-5-5",
  "reminders_list": "Today",
  "entries_dir": "~/Documents/Journal"
}
```

- **`model`:** any model your provider offers. Leave it out to use the default above. You can also set `JOURNAL_MODEL` for a single run.
- **`reminders_list`:** which Reminders list to add to. Leave it out to use your default list.
- **`entries_dir`:** where entries are saved. Defaults to `~/Documents/Journal`.
- **Editor:** journal opens `$VISUAL` or `$EDITOR` (for example `export EDITOR="code --wait"`), falling back to `nano`. In nano, save and finish with Control+X, then Y, then Return.

## Your entries

Each day's entry is a plain Markdown file named by date (`2026-11-27.md`). If you journal twice in one day, the second entry is appended to the same file.

## Privacy

Entries are saved only on your machine. To find action items, the text of each entry, plus anything you type while revising the list, is sent to the AI provider you configured. Their data policies apply. If you'd rather nothing leave your computer, use a local model through [Ollama](https://ollama.com).

## Updating and uninstalling

```bash
uv tool upgrade journal-cli
```

```bash
uv tool uninstall journal-cli
```

Uninstalling leaves your entries and settings in place.

## Development

```bash
git clone https://github.com/au-stin-reece/journal-cli
cd journal-cli
uv venv && uv pip install -e '.[dev]'
.venv/bin/pytest
```

## License

[MIT](LICENSE)
