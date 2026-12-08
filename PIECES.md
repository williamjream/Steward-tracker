# STEWARD -- every piece, explained before you set it up

Steward is one small file that keeps an AI assistant on track in a project and hands routine work to the computer. This page lists every piece of it: what it does, why, what it costs, what it writes, and how to change it or turn it off. Read it before setup and tell your AI which pieces you want and how.

Change a setting any time by telling your AI, which runs:

    python3 .steward/steward.py set KEY VALUE --words "your words"

Every change is written to .steward/record/SETTINGS.md with your words. On/off settings take on or off. Lists take names separated by commas, or none.

## 1. The record  (always on)

**What it does.** Keeps what you decided, in your own words, with who said it, when, and what it replaced. Also your rules for the AI (the charter), what words mean in your project, everything unfinished, every check that passed, and every change to Steward's own settings, with your words.

**Why.** AI assistants go wrong by working from what used to be true. Nothing here is deleted, so a replaced decision is always marked replaced, and the AI can't record a decision or a rule you didn't give.

**What it costs.** Nothing runs. A few small text files.

**What it writes.** record/CHARTER.md, WORDS.md, DECISIONS.md, OPEN.md, ANCHORS.md, SETTINGS.md

**To change or turn it off.** Always on, because every other piece reads it. Edit any of these files yourself whenever you like; the starting charter rules are suggestions you can change or remove.

## 2. The check (start, verify, ANCHOR)

**What it does.** At the start of each session the AI runs start, which prints your words, your rules, the last ANCHOR, what changed, your decisions and the open items. The AI answers from those files: your last message, the last decision, the one next change, and what it is assuming. Each assumption is proved with a file, a line and the exact words on it, or marked open with how it will be checked. verify checks the answers against the files, and only then prints an ANCHOR: a few lines you can read in seconds to see whether the AI is on track.

**Why.** It catches drift before work starts, not after.

**What it costs.** The AI reads the record once per session: all of it after a long gap; otherwise your charter and words only when they changed, and the last part of the decisions. That spends some usage, much less than rereading the project.

**What it writes.** ANSWERS.md, record/ANCHORS.md

**Your choices** (setting = current value):

- `check` = `on` -- Ask for the check at the start of each session and when one is due. Off: no reminders and no 'check due' notices; start and verify still work when you ask.
- `gap_hours` = `6` -- Hours after the last ANCHOR before a check is due; after a longer gap, start prints the whole record instead of the last part.
- `min_assumptions` = `3` -- The fewest assumptions the AI must list in each check.

**To change or turn it off.** set check off. The reminders stop; start and verify still work when you ask for them.

## 3. The change ledger and protected files

**What it does.** The AI registers each change, by file name and kind, before making it. verify won't pass while a changed file isn't registered. Files you protect, and kinds of change you name (for example a new rule at the root of your design), can only be registered with your yes, in your words; verify fails if a protected file changed without that yes.

**Why.** Nothing changes without being announced, and the things you protect don't change without you.

**What it costs.** One short command per change.

**What it writes.** state.json (the registered changes until the next ANCHOR)

**Your choices** (setting = current value):

- `ledger` = `on` -- A changed file must be registered before verify passes. Off: changes are still listed every time, but they don't stop the check.
- `protected` = `(none)` -- Files, folders or patterns that change only with your yes, in your words.
- `kinds` = `change, fix, protected, none` -- The kinds of change the AI may register (for example add root, teaching, test). Your own names are fine.
- `owner_yes_kinds` = `protected` -- Kinds of change that need your yes, in your words, whatever files they touch (for example: protected, root).
- `watch` = `.` -- What Steward watches, relative to the project folder.
- `ignore` = `(none)` -- Folders, files or patterns to leave out of watching, mapping and the ledger.
- `extensions` = `.py, .js, .jsx, .ts, .tsx, .mjs, .cjs, .go, .rs, .java, .kt, .swift, .rb, .php, .c, .h, .cpp, .hpp, .cs, .sh, .ps1, .sql, .json, .yaml, .yml, .toml, .ini, .cfg, .md, .txt, .html, .css, .scss, .vue, .svelte, .r, .lua` -- Kinds of file Steward watches and maps.
- `max_file_mb` = `2` -- Files bigger than this are not watched or mapped.

**To change or turn it off.** set ledger off. Changes are still listed after every command, but they don't stop the check. Registering a protected file still needs your yes.

## 4. The code map

**What it does.** Reads the code and writes MAP.md: every file, what it defines and what it imports. find NAME shows where a name is defined (functions, classes, and names given a value, like x = or self.x =) and where it is used, code before notes. Refreshed by itself when files change.

**Why.** The AI finds code without searching everything, which saves usage. Nothing in it is guessed.

**What it costs.** A rebuild takes a moment, a few seconds on a very large project. On a big project MAP.md becomes a one-line-per-folder summary so it stays cheap to read.

**What it writes.** MAP.md (and MAP_FULL.md on big projects)

**Your choices** (setting = current value):

- `map` = `on` -- Keep the code map (MAP.md) and refresh it when files change.
- `map_max_kb` = `200` -- If the full map is bigger than this, MAP.md keeps one line per folder and the full map goes to MAP_FULL.md, so the AI doesn't spend usage reading it.

**To change or turn it off.** set map off. find still works.

## 5. The helper around every command

**What it does.** Around every shell command the AI runs, Steward writes it to the log, lets it run (it never blocks anything), then reports where things stand in a few lines: how old the last check is, files changed without being registered, the open items. In Claude Code this happens by itself through hooks. Elsewhere the AI runs commands through steward.py run -- <command>.

**Why.** You and the AI both see drift as it happens, and the routine work below gets done without anyone asking.

**What it costs.** Usually well under a second per command. A few lines added to what the AI reads each time (set report quiet to keep only problems and results).

**What it writes.** LOG.md, and Steward's hooks in .claude/settings.json (anything else in that file is left alone)

**Your choices** (setting = current value):

- `hooks` = `auto` (one of: auto, on, off) -- Run Steward around every shell command in Claude Code through .claude/settings.json. auto: on when the project is used with Claude Code.
- `log` = `on` -- Write every command the AI runs to LOG.md.
- `report` = `short` (one of: short, quiet, off) -- What the AI sees after each command. short: a few lines on where things stand. quiet: only problems and results. off: nothing (the work still gets done).
- `full_open_every` = `10` -- Show the whole open list every this many commands (and whenever it changes).
- `python` = `auto` -- The command used to run Steward from hooks. auto: python3, python or py, whichever this computer has.

**To change or turn it off.** set hooks off, set log off, set report quiet or off.

## 6. Background tests

**What it does.** When code changes, Steward copies the project to a temporary frozen copy and runs your tests there in the background, so the AI keeps working and the result belongs to exactly the code that was tested. The result, and how long the run took, is reported at the next command. Nothing runs until the code first changes after setup. A run that goes past the time limit is stopped completely (everything it started) and is not started again until the code changes.

**Why.** Problems show up right after the change that caused them.

**What it costs.** Computer time while tests run (as long as your whole test command takes), and a temporary copy (big folders like node_modules and virtual environments are linked, not copied). If your tests take a long time, give a faster test_command or raise test_timeout_min.

**What it writes.** runs/ (one file per test run)

**Your choices** (setting = current value):

- `tests` = `on` -- Run the tests in the background when code changes.
- `test_command` = `(empty)` -- The command that runs your tests. Found by itself if it can be; empty: no tests.
- `test_timeout_min` = `30` -- Stop a test run after this many minutes (the whole run, everything it started). A run that is stopped is not started again until the code changes. Set it above how long your tests take.

**To change or turn it off.** set tests off, or set test_command to the command you want.

## 7. Installing missing packages

**What it does.** If the tests fail because a package is missing, and your own dependency file (requirements*.txt, pyproject.toml, Pipfile or package.json) lists it, Steward installs it, checks it really works now, and runs the tests again. If your files don't list it, it installs nothing and tells you.

**Why.** It never installs a name your project doesn't declare. A missing file of your own could otherwise be 'fixed' by a stranger's package with the same name.

**What it costs.** An install now and then.

**What it writes.** Nothing in .steward/; the package goes where your project's Python or npm puts it.

**Your choices** (setting = current value):

- `auto_install` = `declared` (one of: declared, off) -- When tests fail on a missing package. declared: install it only if your own dependency file lists it, then check it really imports. off: only report it.

**To change or turn it off.** set auto_install off (it will only report).

## 8. Archive fingerprints

**What it does.** When a new .zip, .tar.gz or .tgz appears in the project folder, Steward writes NAME.sha256 beside it.

**Why.** Later you can prove a saved version hasn't changed.

**What it costs.** Reading the archive once.

**What it writes.** NAME.sha256 next to each archive

**Your choices** (setting = current value):

- `fingerprints` = `on` -- Write a SHA-256 fingerprint file for each new archive in the project folder.

**To change or turn it off.** set fingerprints off.

## 9. Routines

**What it does.** When the AI keeps running the same two commands one after the other, Steward saves them as one routine, run with steward.py routine r1. Small commands (ls, git status and the like) never become routines, and a pair already saved isn't saved again the other way round. A routine nobody uses is retired. Steward writes routines; it never runs one by itself.

**Why.** Repeated mechanical work becomes one step, which saves time and usage.

**What it costs.** Nothing to speak of.

**What it writes.** routines/

**Your choices** (setting = current value):

- `routines` = `on` -- Turn two commands that keep following each other into one routine.
- `routine_at` = `3` -- How many times a pair must repeat before it becomes a routine.
- `retire_after` = `50` -- Retire a routine after this many commands without being used.
- `routine_skip` = `ls, pwd, cd, cat, echo, clear, head, tail, less, which, whoami, date, dir, type, git status, git diff, git log, git show, git branch` -- Commands too small to become routines (matched on the first word or two).

**To change or turn it off.** set routines off.

## 10. The rules block in your AI's instruction file

**What it does.** Adds a short block, between two markers, to the file your AI reads at the start (CLAUDE.md, AGENTS.md, .cursorrules or GEMINI.md), telling it to run the check and register changes. If the project has none of these, it uses CLAUDE.md when the project is used with Claude Code, otherwise AGENTS.md. Nothing else in that file is touched.

**Why.** Assistants without hooks still know to use Steward.

**What it costs.** About ten lines of what the AI reads each session.

**What it writes.** the block in your agent file

**Your choices** (setting = current value):

- `agent_files` = `auto` -- Where the short rules block goes. auto: whichever of CLAUDE.md, AGENTS.md, .cursorrules and GEMINI.md exist; if none, CLAUDE.md when the project is used with Claude Code, otherwise AGENTS.md. Or a list of file names, or none.

**To change or turn it off.** set agent_files none (uninstall also removes it).

## Changing Steward itself

Anything the settings don't cover, your AI can change in steward.py for you. It should explain the change to you first in plain words, make it only with your yes (registered with your words), record it as a decision, then run `python3 .steward/steward.py selfcheck`, which tests Steward in a scratch folder and says plainly what passed and what failed.

Steward by William J. Ream. CC BY 4.0: free to use, share and adapt, with credit.
