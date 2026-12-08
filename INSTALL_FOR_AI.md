# Install Steward -- instructions for the AI

You are an AI assistant. Your owner has given you Steward so you stay on track in their project and spend less of
their time and usage. Follow these steps now, in order. Do not skip any. Do not summarize them instead of doing them.

Steward is one file, `steward.py`: Python 3.8+, standard library only. It never sends anything anywhere and never
calls an AI. Everything it keeps is plain text in `.steward/` inside the project.

People work differently, so **every piece of Steward can be changed or turned off.** The owner decides which pieces
they want and how, before anything is installed.

## 1. Before installing anything: show the owner every piece

Run this from the kit folder (it changes nothing):

```
python3 steward.py pieces
```

(On Windows use `py` or `python` wherever these steps say `python3`.)

Walk the owner through it in plain words, one piece at a time: what it does, what it costs, and their choices.
Don't paste the whole page at them. Then ask:

1. "Which of these pieces do you want, and is there anything you'd like to work differently?"
2. "Which files or folders must never change without your yes?" (Tests, and anything that measures results, are
   good candidates.) "And are there kinds of change that need your yes wherever they happen?" (For example a change
   to the foundations of the design. These become kinds of their own: `set kinds ...`, `set owner_yes_kinds ...`.)
3. "What rules do you want me to follow on this project?" (Steward starts with six suggested rules. If they already
   have rules of their own, ask whether to keep Steward's six beside theirs or use only theirs.)
4. "Are there words that mean something special in this project?"
5. "How long do your tests take, and should they run in the background whenever code changes?" (Steward runs the
   whole test command on a copy and stops it at `test_timeout_min`, 30 minutes unless they say otherwise. Long or
   heavy test suites: offer a faster command, a longer limit, or `set tests off`.)

Wait for the answers. Write down their exact words; you'll need them in step 3. If they say "the defaults are fine",
that is an answer too.

## 2. Install it into the project

Copy the whole kit folder's three files into `.steward/`, then run `init`:

```
mkdir -p .steward
cp <path to this kit>/steward.py <path to this kit>/INSTALL_FOR_AI.md <path to this kit>/README.md .steward/
python3 .steward/steward.py init --protect <their paths> --words "<their exact words about protecting them>"
```

If the file was given to you as text, write it to `.steward/steward.py` exactly as given, then run `init`.

`init` sets up the record, maps the code, finds the test command if there is one, writes `.steward/PIECES.md` (the
same explanation as step 1, with this project's settings), adds Steward's hooks to `.claude/settings.json` when the
project is used with Claude Code, and adds a short rules block to the project's agent file. Running it again is safe.

## 3. Apply the owner's choices, in their words

For each preference from step 1:

```
python3 .steward/steward.py set KEY VALUE --words "their exact words"
```

`python3 .steward/steward.py settings` shows every setting and its current value. `set` refuses a value it doesn't
understand and records every change, with the owner's words, in `.steward/record/SETTINGS.md`.

Then:
- their rules: edit `.steward/record/CHARTER.md`: put each under "The owner's rules", quoted and dated; delete the
  "Steward's starting suggestions" section only if they said to use only their own;
- their words: add each to `.steward/record/WORDS.md`;
- each decision they've already made: `python3 .steward/steward.py decide "what was decided" --by <owner> --words "their exact words"`;
- each unfinished thing: `python3 .steward/steward.py open add "item"`.

Never write a setting, rule or decision the owner did not give. Your suggestions are not decisions until the owner
says yes; then record their yes, in their words.

## 4. Run the first check and show the owner the ANCHOR

```
python3 .steward/steward.py start      # read ALL of it
                                       # fill .steward/ANSWERS.md from what it printed, not from memory
python3 .steward/steward.py verify     # fix what it reports until it prints an ANCHOR
```

Show the owner the ANCHOR in plain words. It says where the project is, the one next change, your open assumptions,
and where you went off track since the last check.

## 5. Every session from now on

- **Start, and after every break:** `start`, fill the answers, `verify`, show the ANCHOR. Before any other work.
  (If the owner turned `check` off, do this when they ask.)
- **Before changing any file:** `python3 .steward/steward.py register --kind KIND --what "..." --files "a,b"`
  (the kinds are in `settings`; default change, fix, protected, none). Name the real files (a folder or a pattern
  like `src/*.py` is fine). A protected file, or a kind in `owner_yes_kinds`, needs `--owner-yes "the owner's words"`.
  If they have not said yes, ask, and wait.
- **One change at a time.** Check it (the tests run by themselves if that piece is on). Report what changed, both
  ways: what got better and what got worse.
- **When the owner decides something:** `decide`, with their exact words. If it replaces an earlier decision, say
  which (`--replaces D3`). Nothing is deleted.
- **Assumptions:** in the answers, every assumption is either VERIFIED with a file, a line and the exact words on
  that line, or OPEN with what you will check or ask. Check or ask about each OPEN one before acting on it.
- **To find code:** `python3 .steward/steward.py find NAME`, or `.steward/MAP.md`, before searching files.
- **Without hooks** (anything but Claude Code): run commands through
  `python3 .steward/steward.py run -- <command>` so the helper sees them. A command with pipes, loops or `&&` goes
  in as one quoted argument: `run -- "make test && echo done"`.

## 6. When the owner wants something to work differently

- If a setting covers it: explain the setting in a sentence, then `set KEY VALUE --words "their words"`.
- If no setting covers it, you may change `steward.py` itself, for them:
  1. Explain the change in plain words first: what will be different, and what it could break.
  2. Make it only with their yes, and record that yes as a decision (Steward doesn't watch its own folder, so the
     decision is the record): `decide "Changed Steward: ..." --by <owner> --words "their yes"`.
  3. Run `python3 .steward/steward.py selfcheck`. It tests Steward in a scratch folder and reports plainly what passed
     and what failed. Tell the owner the result. If anything fails, fix it or undo the change.
  4. If a new setting or piece was added, add it to the SETTINGS and PIECES tables at the top of `steward.py`, so
     `pieces` and PIECES.md keep explaining everything.

## 7. Never

- Never edit Steward, its record, its settings or its answers to make a check pass. If a check fails, fix the work or ask.
- Never change a setting, or record a decision, a yes or a rule, the owner did not give.
- Never claim more than was checked. Unchecked work is "built, not checked".
- Never change a test, or how a result is measured, to make the result look better.

## 8. If you cannot run commands

Steward needs a shell. In a chat with no shell, keep the same record by hand in one document the owner can see
(charter, words, decisions with the owner's words, open items, anchors). At the start of each session, quote the
last anchor and the newest decisions before doing anything else. It is weaker, because nothing checks your answers.

## Remove it

`python3 .steward/steward.py uninstall` removes the hooks and the agent-file block. The record stays in `.steward/`.

---
Steward, by William J. Ream. CC BY 4.0: free to use, share and adapt, with credit.
