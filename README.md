# journal

A morning journaling CLI for macOS. Write a journal entry in your editor, and Claude extracts action items and sends them to your [Things 3](https://culturedcode.com/things/) inbox.

## How it works

1. Run `journal` — your text editor opens
2. Write your morning journal entry, save, and close
3. Claude reads your entry and pulls out concrete action items
4. Review the list — accept, revise with natural language feedback, or skip
5. Confirmed items get sent to your Things 3 inbox

## Setup

Requires Python 3.9+ and an [Anthropic API key](https://console.anthropic.com/).

```bash
git clone <repo-url> ~/Documents/journal
cd ~/Documents/journal
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```

Create a `.env` file with your API key:

```bash
cp .env.example .env
# edit .env and add your key
```

## Run from anywhere

Add this alias to your `~/.zshrc` (or `~/.bashrc`):

```bash
alias journal="source ~/Documents/journal/.venv/bin/activate && ~/Documents/journal/.venv/bin/journal"
```

Then reload your shell:

```bash
source ~/.zshrc
```

Now you can type `journal` from any terminal.

## Configuration

- **Editor:** Set the `EDITOR` environment variable to use your preferred editor (defaults to `nano`). Example: `export EDITOR=vim`
- **API key:** Set `ANTHROPIC_API_KEY` in your `.env` file or export it in your shell.

## Journal entries

Entries are saved as markdown files in the `entries/` directory, named by date (`2025-01-15.md`). Multiple entries on the same day are appended to the same file.
