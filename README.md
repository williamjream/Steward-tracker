# Steward

**Keeps an AI coding assistant on track in any project, and hands the routine work to the computer.**
By William J. Ream. Free under CC BY 4.0. Version 2.1.

Works with Claude Code, OpenAI Codex, Cursor, Gemini CLI, Aider and any AI assistant that can run commands. One Python
file, standard library only: no install, no account, no network, no AI calls of its own.

AI assistants drift in long projects. They forget what was decided, work from a summary instead of the files, guess
instead of asking, change things nobody approved, and re-read the whole project every session, which spends your
usage. Steward is one small file that fixes that from inside the project.

## Read what it does first

Every piece of Steward is explained in **PIECES.md** in this folder: what it does, why, what it costs, what it writes,
and how to change it or turn it off. People work differently, so every piece except the record can be switched off
or adjusted. Read it, or have your AI walk you through it, before you install anything.

## Install it in one sentence

Give your AI this folder and say:

> **Install Steward from INSTALL_FOR_AI.md and follow it.**

It explains every piece to you first, asks what you want and how, installs it with your choices, records your
answers in your words, and shows you its first ANCHOR.

Needs: an AI that can run commands in your project (Claude Code, Codex, Cursor, Gemini CLI and similar), and
Python 3.8 or newer. Nothing to download, no account, no network, no AI calls of its own. Everything it keeps is
plain text in `.steward/`.

## What it does

| | |
| --- | --- |
| **Remembers what you decided** | Every decision is kept in your exact words, with who said it, when, and what it replaced. Nothing is deleted, so the AI can't work from an old decision without seeing it was replaced. |
| **Makes the AI prove it's on track** | At the start of every session the AI answers from the files, not from memory: what you last said, the last decision, the one next change, and every assumption it's making, each proved with a file, a line and the exact words on it, or marked open with how it will be checked. Steward checks every answer and only then prints an **ANCHOR**: a few lines you can read in seconds. |
| **Nothing changes unannounced** | Every change is registered, by file name and kind, before it's made. Files you protect, and kinds of change you name (say, anything touching your design's foundations), change only with your yes, in your words. A change nobody registered is reported every time. |
| **Maps the code without guessing** | A map of every file, what it defines and what it imports, built by reading the code. `find NAME` shows where anything is defined and used. On big projects the map stays small. |
| **Works around every command** | Records the command, lets it run (it never blocks the AI), then reports where the project stands in a few lines, or only the problems if you prefer. |
| **Does the routine work itself** | Runs your tests in the background on a frozen copy when code changes, and stops the whole run if it goes past your time limit. Installs a missing package only if your own dependency file lists it, then checks it works. Fingerprints new archives. Turns commands the AI keeps repeating into one-step routines. |
| **Keeps the open list** | Everything unfinished stays in one place, so nothing is lost between sessions. |
| **Fits how you work** | `set KEY VALUE` changes any setting; each change is recorded with your words. Your AI can change Steward itself for you, then run `selfcheck` to prove it still works. |

## The commands

```
python3 steward.py pieces                      # explain every piece (works before setup)
python3 .steward/steward.py init [--protect PATH ...] [--test "CMD"] [--words "..."]
python3 .steward/steward.py settings | set KEY VALUE --words "your words"
python3 .steward/steward.py start | verify
python3 .steward/steward.py register --kind KIND --what "..." --files "a,b" [--owner-yes "..."]
python3 .steward/steward.py decide "..." --by NAME --words "their exact words" [--replaces D3]
python3 .steward/steward.py open [add "item" | done N]
python3 .steward/steward.py map | find NAME | status
python3 .steward/steward.py run -- <command> | routine [NAME]
python3 .steward/steward.py selfcheck | uninstall
```

On Windows, use `py` or `python` in place of `python3`.

## What's in `.steward/`

`record/` (CHARTER, WORDS, DECISIONS, OPEN, ANCHORS, SETTINGS: worth keeping in git) Â· `PIECES.md` Â· `MAP.md` Â·
`LOG.md` Â· `runs/` Â· `routines/` Â· `config.json` Â· `state.json`. All plain text you can read and edit yourself.

## Why it exists

Long sessions with an AI assistant drift: decisions get lost in summaries, settled questions get reopened, and
changes appear that nobody approved. Steward was built while raising Joe, a research AI project, where that drift
cost days. It keeps the project's memory in plain files the AI must answer from, and checks the answers.

## Limits, plainly

- It can make the AI answer from the files and prove its assumptions. It can't make the AI's words honest; that's
  what the ANCHOR is for. You read it, and you'll know.
- Automatic hooks work in Claude Code. Elsewhere the AI runs commands through `steward.py run`, and the rules block
  in your agent file tells it to.
- The code map reads Python fully and most other languages by their definitions and imports. It doesn't read PDFs or
  images.
- Tested on Linux with Python 3.8, 3.10, 3.11, 3.12 and 3.13 (`selfcheck`: 25 of 25 on each), and on a real
  research project of about 170 files. Written to work on macOS and Windows (no shell-only tricks, UTF-8
  everywhere), but not yet tested there.
- Background tests run your whole test command. If it takes long, give Steward a faster one (`set test_command`)
  or a longer limit (`set test_timeout_min`), or turn them off (`set tests off`).

---
Steward, by William J. Ream. CC BY 4.0: free to use, share and adapt, with credit.
