#!/usr/bin/env python3
"""STEWARD -- keeps an AI on track in any project, and does the routine work for it.

By William J. Ream. Free to use, share and adapt under CC BY 4.0 (credit: William J. Ream).

One file. Python 3.8 or newer, standard library only. No network, no AI calls, no account.
Everything it keeps is plain text in <project>/.steward/.

Every piece, what it does, what it costs, and how to change or turn it off:
    python3 steward.py pieces          (works before setup; also written to PIECES.md)

Commands (run from the project folder):  python3 .steward/steward.py <command>
  pieces [--write FILE]                      explain every piece and its settings (works before setup)
  init [--protect PATH ...] [--test "CMD"] [--words "..."]   set up, or update (safe to run again)
  settings                                   show the current settings
  set KEY VALUE --words "owner's words"      change a setting; recorded with the owner's words
  start / verify                             the check (start of every session, and after any break)
  register --kind KIND --what "..." --files "a,b" [--owner-yes "owner's words"]   (kinds: see `settings`)
  decide "what was decided" --by NAME --words "their exact words" [--replaces D3]
  open [add "item" | done N ["where"]]       the open items
  map / find NAME                            the code map
  status                                     where the project stands, in a few lines
  run -- <command>                           run a command through the helper (when hooks are not available)
  routine [NAME]                             list the routines, or run one
  selfcheck                                  test Steward itself in a scratch folder (run after any customizing)
  uninstall                                  remove the hooks and agent-file blocks (keeps .steward/)
  pre / post / session                       hook entry points (Claude Code)
"""
import argparse, ast, copy, fnmatch, hashlib, json, os, random, re, shlex, shutil, signal, subprocess, sys, tempfile, time

VERSION = "2.1"
WINDOWS = os.name == "nt"
ME = os.path.abspath(__file__)
HERE = os.path.dirname(ME)
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == ".steward" else os.getcwd()
S = os.path.join(ROOT, ".steward")
F = lambda *p: os.path.join(S, *p)
REC = lambda name: F("record", name)

SKIP_ANY = {".git", ".hg", ".svn", ".steward", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
            ".cache", ".idea", ".vscode", ".claude"}
LINK_ANY = {"node_modules", ".venv", "venv", "env", "target"}      # never watched; linked (not copied) for tests
SKIP_TOP = {"dist", "build", ".next"}                                # not watched when at the top of the project
MARK_A, MARK_B = "<!-- steward:begin -->", "<!-- steward:end -->"
AGENT_NAMES = ("CLAUDE.md", "AGENTS.md", ".cursorrules", "GEMINI.md")

# ============================================================================================== the pieces
# Every setting: (key, default, piece, allowed values or None, what it means). This table IS the documentation:
# `pieces` and PIECES.md are written from it, so they can't disagree with what the code does.
SETTINGS = [
    ("check", True, "check", None, "Ask for the check at the start of each session and when one is due. "
     "Off: no reminders and no 'check due' notices; start and verify still work when you ask."),
    ("gap_hours", 6, "check", None, "Hours after the last ANCHOR before a check is due; after a longer gap, "
     "start prints the whole record instead of the last part."),
    ("min_assumptions", 3, "check", None, "The fewest assumptions the AI must list in each check."),
    ("ledger", True, "ledger", None, "A changed file must be registered before verify passes. "
     "Off: changes are still listed every time, but they don't stop the check."),
    ("protected", [], "ledger", None, "Files, folders or patterns that change only with your yes, in your words."),
    ("kinds", ["change", "fix", "protected", "none"], "ledger", None, "The kinds of change the AI may register "
     "(for example add root, teaching, test). Your own names are fine."),
    ("owner_yes_kinds", ["protected"], "ledger", None, "Kinds of change that need your yes, in your words, whatever "
     "files they touch (for example: protected, root)."),
    ("watch", ["."], "ledger", None, "What Steward watches, relative to the project folder."),
    ("ignore", [], "ledger", None, "Folders, files or patterns to leave out of watching, mapping and the ledger."),
    ("extensions", [".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".swift", ".rb",
                    ".php", ".c", ".h", ".cpp", ".hpp", ".cs", ".sh", ".ps1", ".sql", ".json", ".yaml", ".yml",
                    ".toml", ".ini", ".cfg", ".md", ".txt", ".html", ".css", ".scss", ".vue", ".svelte", ".r", ".lua"],
     "ledger", None, "Kinds of file Steward watches and maps."),
    ("max_file_mb", 2, "ledger", None, "Files bigger than this are not watched or mapped."),
    ("map", True, "map", None, "Keep the code map (MAP.md) and refresh it when files change."),
    ("map_max_kb", 200, "map", None, "If the full map is bigger than this, MAP.md keeps one line per folder and the "
     "full map goes to MAP_FULL.md, so the AI doesn't spend usage reading it."),
    ("hooks", "auto", "helper", ["auto", "on", "off"], "Run Steward around every shell command in Claude Code "
     "through .claude/settings.json. auto: on when the project is used with Claude Code."),
    ("log", True, "helper", None, "Write every command the AI runs to LOG.md."),
    ("report", "short", "helper", ["short", "quiet", "off"], "What the AI sees after each command. short: a few "
     "lines on where things stand. quiet: only problems and results. off: nothing (the work still gets done)."),
    ("full_open_every", 10, "helper", None, "Show the whole open list every this many commands (and whenever it changes)."),
    ("python", "auto", "helper", None, "The command used to run Steward from hooks. auto: python3, python or py, "
     "whichever this computer has."),
    ("tests", True, "tests", None, "Run the tests in the background when code changes."),
    ("test_command", "", "tests", None, "The command that runs your tests. Found by itself if it can be; empty: no tests."),
    ("test_timeout_min", 30, "tests", None, "Stop a test run after this many minutes (the whole run, everything it "
     "started). A run that is stopped is not started again until the code changes. Set it above how long your "
     "tests take."),
    ("auto_install", "declared", "packages", ["declared", "off"], "When tests fail on a missing package. declared: "
     "install it only if your own dependency file lists it, then check it really imports. off: only report it."),
    ("fingerprints", True, "fingerprints", None, "Write a SHA-256 fingerprint file for each new archive in the project folder."),
    ("routines", True, "routines", None, "Turn two commands that keep following each other into one routine."),
    ("routine_at", 3, "routines", None, "How many times a pair must repeat before it becomes a routine."),
    ("retire_after", 50, "routines", None, "Retire a routine after this many commands without being used."),
    ("routine_skip", ["ls", "pwd", "cd", "cat", "echo", "clear", "head", "tail", "less", "which", "whoami", "date",
                      "dir", "type", "git status", "git diff", "git log", "git show", "git branch"],
     "routines", None, "Commands too small to become routines (matched on the first word or two)."),
    ("agent_files", "auto", "rules", None, "Where the short rules block goes. auto: whichever of CLAUDE.md, AGENTS.md, "
     ".cursorrules and GEMINI.md exist; if none, CLAUDE.md when the project is used with Claude Code, otherwise "
     "AGENTS.md. Or a list of file names, or none."),
]
KEYS = [x[0] for x in SETTINGS]
SET_BY_KEY = {x[0]: x for x in SETTINGS}

PIECES = [
    dict(id="record", name="The record", always=True,
         does="Keeps what you decided, in your own words, with who said it, when, and what it replaced. Also your "
              "rules for the AI (the charter), what words mean in your project, everything unfinished, every check "
              "that passed, and every change to Steward's own settings, with your words.",
         why="AI assistants go wrong by working from what used to be true. Nothing here is deleted, so a replaced "
             "decision is always marked replaced, and the AI can't record a decision or a rule you didn't give.",
         costs="Nothing runs. A few small text files.",
         writes="record/CHARTER.md, WORDS.md, DECISIONS.md, OPEN.md, ANCHORS.md, SETTINGS.md",
         off="Always on, because every other piece reads it. Edit any of these files yourself whenever you like; "
             "the starting charter rules are suggestions you can change or remove."),
    dict(id="check", name="The check (start, verify, ANCHOR)",
         does="At the start of each session the AI runs start, which prints your words, your rules, the last ANCHOR, "
              "what changed, your decisions and the open items. The AI answers from those files: your last message, "
              "the last decision, the one next change, and what it is assuming. Each assumption is proved with a "
              "file, a line and the exact words on it, or marked open with how it will be checked. verify checks the "
              "answers against the files, and only then prints an ANCHOR: a few lines you can read in seconds to see "
              "whether the AI is on track.",
         why="It catches drift before work starts, not after.",
         costs="The AI reads the record once per session: all of it after a long gap; otherwise your charter and "
               "words only when they changed, and the last part of the decisions. That spends some usage, much less "
               "than rereading the project.",
         writes="ANSWERS.md, record/ANCHORS.md",
         off="set check off. The reminders stop; start and verify still work when you ask for them."),
    dict(id="ledger", name="The change ledger and protected files",
         does="The AI registers each change, by file name and kind, before making it. verify won't pass while a "
              "changed file isn't registered. Files you protect, and kinds of change you name (for example a new "
              "rule at the root of your design), can only be registered with your yes, in your words; verify fails "
              "if a protected file changed without that yes.",
         why="Nothing changes without being announced, and the things you protect don't change without you.",
         costs="One short command per change.",
         writes="state.json (the registered changes until the next ANCHOR)",
         off="set ledger off. Changes are still listed after every command, but they don't stop the check. "
             "Registering a protected file still needs your yes."),
    dict(id="map", name="The code map",
         does="Reads the code and writes MAP.md: every file, what it defines and what it imports. find NAME shows "
              "where a name is defined (functions, classes, and names given a value, like x = or self.x =) and "
              "where it is used, code before notes. Refreshed by itself when files change.",
         why="The AI finds code without searching everything, which saves usage. Nothing in it is guessed.",
         costs="A rebuild takes a moment, a few seconds on a very large project. On a big project MAP.md becomes a "
               "one-line-per-folder summary so it stays cheap to read.",
         writes="MAP.md (and MAP_FULL.md on big projects)",
         off="set map off. find still works."),
    dict(id="helper", name="The helper around every command",
         does="Around every shell command the AI runs, Steward writes it to the log, lets it run (it never blocks "
              "anything), then reports where things stand in a few lines: how old the last check is, files changed "
              "without being registered, the open items. In Claude Code this happens by itself through hooks. "
              "Elsewhere the AI runs commands through steward.py run -- <command>.",
         why="You and the AI both see drift as it happens, and the routine work below gets done without anyone asking.",
         costs="Usually well under a second per command. A few lines added to what the AI reads each time "
               "(set report quiet to keep only problems and results).",
         writes="LOG.md, and Steward's hooks in .claude/settings.json (anything else in that file is left alone)",
         off="set hooks off, set log off, set report quiet or off."),
    dict(id="tests", name="Background tests",
         does="When code changes, Steward copies the project to a temporary frozen copy and runs your tests there in "
              "the background, so the AI keeps working and the result belongs to exactly the code that was tested. "
              "The result, and how long the run took, is reported at the next command. Nothing runs until the code "
              "first changes after setup. A run that goes past the time limit is stopped completely (everything it "
              "started) and is not started again until the code changes.",
         why="Problems show up right after the change that caused them.",
         costs="Computer time while tests run (as long as your whole test command takes), and a temporary copy (big "
               "folders like node_modules and virtual environments are linked, not copied). If your tests take a long "
               "time, give a faster test_command or raise test_timeout_min.",
         writes="runs/ (one file per test run)",
         off="set tests off, or set test_command to the command you want."),
    dict(id="packages", name="Installing missing packages",
         does="If the tests fail because a package is missing, and your own dependency file (requirements*.txt, "
              "pyproject.toml, Pipfile or package.json) lists it, Steward installs it, checks it really works now, "
              "and runs the tests again. If your files don't list it, it installs nothing and tells you.",
         why="It never installs a name your project doesn't declare. A missing file of your own could otherwise be "
             "'fixed' by a stranger's package with the same name.",
         costs="An install now and then.",
         writes="Nothing in .steward/; the package goes where your project's Python or npm puts it.",
         off="set auto_install off (it will only report)."),
    dict(id="fingerprints", name="Archive fingerprints",
         does="When a new .zip, .tar.gz or .tgz appears in the project folder, Steward writes NAME.sha256 beside it.",
         why="Later you can prove a saved version hasn't changed.",
         costs="Reading the archive once.",
         writes="NAME.sha256 next to each archive",
         off="set fingerprints off."),
    dict(id="routines", name="Routines",
         does="When the AI keeps running the same two commands one after the other, Steward saves them as one "
              "routine, run with steward.py routine r1. Small commands (ls, git status and the like) never become "
              "routines, and a pair already saved isn't saved again the other way round. A routine nobody uses is "
              "retired. Steward writes routines; it never runs one by itself.",
         why="Repeated mechanical work becomes one step, which saves time and usage.",
         costs="Nothing to speak of.",
         writes="routines/",
         off="set routines off."),
    dict(id="rules", name="The rules block in your AI's instruction file",
         does="Adds a short block, between two markers, to the file your AI reads at the start (CLAUDE.md, AGENTS.md, "
              ".cursorrules or GEMINI.md), telling it to run the check and register changes. If the project has none "
              "of these, it uses CLAUDE.md when the project is used with Claude Code, otherwise AGENTS.md. Nothing "
              "else in that file is touched.",
         why="Assistants without hooks still know to use Steward.",
         costs="About ten lines of what the AI reads each session.",
         writes="the block in your agent file",
         off="set agent_files none (uninstall also removes it)."),
]

RECORD_FILES = {
    "CHARTER.md": """# CHARTER -- the owner's rules for working on this project
# Written in the OWNER'S words. The AI adds a rule only when the owner states it, quoting them and dating it.

## The owner's rules
(none yet -- add each rule the owner gives, quoted and dated)

## Steward's starting suggestions
# The owner may keep, change or remove any of these. If the owner has rules of their own and says to use only
# theirs, delete this whole section.
1. Ask before guessing. If something is unclear, ask the owner; do not decide it alone.
2. One change at a time. Register it before making it. Check it after. Report what changed, both ways.
3. Claim nothing past what was checked. Unchecked work is called "built, not checked".
4. Protected files change only with the owner's yes, in the owner's words.
5. Never change a test, or how something is measured, to make a result look better.
6. Start every session, and resume after every break, with the check (start, then verify), and show the ANCHOR.
""",
    "WORDS.md": """# WORDS -- what words mean in THIS project
# Ordinary meanings can be wrong here. When a word pulls toward its ordinary meaning, this page wins.
# Format: - **word** -- what it means here (who defined it, when)
""",
    "DECISIONS.md": """# DECISIONS -- what the owner decided, newest last
# Written with: python3 .steward/steward.py decide "..." --by NAME --words "their exact words" [--replaces D#]
# A decision is never deleted. When one is replaced, the new one names it, and the old one is marked REPLACED.
""",
    "OPEN.md": """# OPEN -- everything not finished, so nothing is lost
# - [ ] open item     - [x] done item (with where it was done)
""",
    "ANCHORS.md": """# ANCHORS -- every check that passed, newest last
""",
    "SETTINGS.md": """# SETTINGS -- every change to Steward's own settings, with whose words, newest last
# Written by: python3 .steward/steward.py set KEY VALUE --words "the owner's words"
""",
}

AGENT_RULES = """## Steward (keeps the AI on track in this project)
This project uses Steward (`.steward/`). Before any other work in a session, and after any break:
1. `{py} .steward/steward.py start` -- read ALL of what it prints.
2. Fill `.steward/ANSWERS.md` from the files it printed, not from memory.
3. `{py} .steward/steward.py verify` -- fix what it reports until it prints an ANCHOR; show the ANCHOR to the owner.
Before changing a file: `{py} .steward/steward.py register ...` (protected files need the owner's yes in their words).
When the owner decides something: `{py} .steward/steward.py decide ...` with their exact words.
To find code: `{py} .steward/steward.py find NAME` or `.steward/MAP.md`, before searching.
Change Steward's settings only when the owner asks: `set KEY VALUE --words "their words"`. Never edit Steward to pass a check.
What each piece does: `.steward/PIECES.md`.{more}
"""


# ============================================================================================== basics
def rd(p):
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


def wr(p, t):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)


def ap(p, t):
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(t)


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def norm(p):
    """A project path written one way everywhere: relative, forward slashes, no leading ./ or trailing /."""
    p = str(p).strip().strip('"').strip("'")
    if os.path.isabs(p):
        p = os.path.relpath(p, ROOT)
    p = p.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/") or "."


def rel(p):
    return norm(os.path.relpath(p, ROOT))


def matches(f, entry):
    """Whole-name matching only: the file itself, a folder that contains it, or a pattern (*, ?) that fits it."""
    e = norm(entry)
    return f == e or f.startswith(e + "/") or (any(ch in e for ch in "*?[") and fnmatch.fnmatch(f, e))


def defaults():
    return {k: copy.deepcopy(d) for k, d, *_ in SETTINGS}


def cfg():
    c = defaults()
    if os.path.exists(F("config.json")):
        try:
            c.update({k: v for k, v in json.loads(rd(F("config.json"))).items() if k in SET_BY_KEY})
        except ValueError:
            sys.exit("Steward: .steward/config.json is not valid JSON. Fix it by hand, or delete it and run init.")
    return c


def save_cfg(c):
    wr(F("config.json"), json.dumps({k: c[k] for k in KEYS}, indent=2) + "\n")


def state():
    s = {}
    if os.path.exists(F("state.json")):
        try:
            s = json.loads(rd(F("state.json")))
        except ValueError:
            shutil.move(F("state.json"), F("state.json.damaged-" + time.strftime("%Y%m%d%H%M%S")))
            s = {}
    for k, v in {"anchors": [], "snapshot": {}, "registered": [], "started": None, "n": 0, "digest": "",
                 "tests": None, "tested": "", "routines": {}, "pairs": {}, "last": "", "mapped": "",
                 "agent_written": []}.items():
        s.setdefault(k, v)
    for r in s["registered"]:                                   # older versions kept files as one string
        if isinstance(r.get("files"), str):
            r["files"] = [norm(x) for x in r["files"].split(",") if x.strip()]
    return s


def save(s):
    tmp = F("state.json.tmp")
    wr(tmp, json.dumps(s, indent=1))
    os.replace(tmp, F("state.json"))


def need_init():
    if not os.path.exists(F("config.json")):
        sys.exit("Steward is not set up here. Read what it does first: python3 steward.py pieces\n"
                 "Then set it up: python3 .steward/steward.py init")


def pyname(c=None):
    v = (c or {}).get("python", "auto")
    if v and v != "auto":
        return v
    if WINDOWS:
        return "py" if shutil.which("py") else "python"
    return "python3" if shutil.which("python3") else "python"


class Lock:
    """Hooks can fire close together; this keeps two of them from writing the state at once."""
    def __init__(self):
        self.p, self.mine = F("lock"), False

    def __enter__(self):
        if not os.path.isdir(S):
            return self
        end = time.time() + 15
        while True:
            try:
                fd = os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                self.mine = True
                return self
            except OSError:
                try:
                    if time.time() - os.path.getmtime(self.p) > 60:        # left behind by a crash
                        os.remove(self.p)
                        continue
                except OSError:
                    continue
                if time.time() > end:
                    return self
                time.sleep(0.05)

    def __exit__(self, *e):
        if self.mine:
            try:
                os.remove(self.p)
            except OSError:
                pass


# ============================================================================================== watching
def ignored(r, c):
    return any(matches(r, x) for x in c["ignore"])


def walk(c):
    exts, out = tuple(x.lower() for x in c["extensions"]), set()
    for w in c["watch"]:
        base = os.path.join(ROOT, w)
        if os.path.isfile(base):
            out.add(rel(base))
            continue
        for d, ds, fs in os.walk(base):
            top = os.path.abspath(d) == os.path.abspath(ROOT)
            ds[:] = sorted(x for x in ds if x not in SKIP_ANY and x not in LINK_ANY and not (top and x in SKIP_TOP)
                           and not ignored(rel(os.path.join(d, x)), c))
            for f in sorted(fs):
                p = os.path.join(d, f)
                r = rel(p)
                if not f.lower().endswith(exts) or ignored(r, c) or os.path.islink(p):
                    continue
                try:
                    if os.path.getsize(p) <= c["max_file_mb"] * 1e6:
                        out.add(r)
                except OSError:
                    pass
    return sorted(out)


def sha_file(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def snapshot(c):
    return {f: sha_file(os.path.join(ROOT, f)) for f in walk(c)}


def digest_of(snap):
    return hashlib.sha256(json.dumps(snap, sort_keys=True).encode()).hexdigest()


def changed(s, snap):
    old = s["snapshot"]
    return [(f, "new" if f not in old else "gone" if f not in snap else "changed")
            for f in sorted(set(old) | set(snap)) if old.get(f) != snap.get(f)]


def protected(c, f):
    return any(matches(f, p) for p in c["protected"])


def covered(f, regs):
    return any(matches(f, e) for r in regs for e in r["files"])


def owner_yes_for(f, regs):
    return any(r.get("owner_yes") and any(matches(f, e) for e in r["files"]) for r in regs)


def last_decision():
    hs = re.findall(r"^## (D\d+ .*)$", rd(REC("DECISIONS.md")) if os.path.exists(REC("DECISIONS.md")) else "", re.M)
    return hs[-1] if hs else ""


def open_items():
    t = rd(REC("OPEN.md")) if os.path.exists(REC("OPEN.md")) else ""
    return [(i + 1, m) for i, m in enumerate(re.findall(r"^- \[ \] (.*)$", t, re.M))]


def read_rec(name):
    return rd(REC(name)) if os.path.exists(REC(name)) else ""


# ============================================================================================== pieces & settings
def fmt(v):
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, list):
        return ", ".join(v) if v else "(none)"
    return str(v) if v != "" else "(empty)"


def pieces_text(c=None):
    c = c or defaults()
    L = ["# STEWARD -- every piece, explained before you set it up", "",
         "Steward is one small file that keeps an AI assistant on track in a project and hands routine work to the "
         "computer. This page lists every piece of it: what it does, why, what it costs, what it writes, and how to "
         "change it or turn it off. Read it before setup and tell your AI which pieces you want and how.", "",
         "Change a setting any time by telling your AI, which runs:", "",
         "    python3 .steward/steward.py set KEY VALUE --words \"your words\"", "",
         "Every change is written to .steward/record/SETTINGS.md with your words. On/off settings take on or off. "
         "Lists take names separated by commas, or none.", ""]
    for i, p in enumerate(PIECES, 1):
        L += ["## %d. %s%s" % (i, p["name"], "  (always on)" if p.get("always") else ""), "",
              "**What it does.** " + p["does"], "", "**Why.** " + p["why"], "",
              "**What it costs.** " + p["costs"], "", "**What it writes.** " + p["writes"], ""]
        own = [x for x in SETTINGS if x[2] == p["id"]]
        if own:
            L += ["**Your choices** (setting = current value):", ""]
            for k, d, _, choices, meaning in own:
                L.append("- `%s` = `%s`%s -- %s" % (k, fmt(c[k]), " (one of: %s)" % ", ".join(choices) if choices else "",
                                                     meaning))
            L.append("")
        L += ["**To change or turn it off.** " + p["off"], ""]
    L += ["## Changing Steward itself", "",
          "Anything the settings don't cover, your AI can change in steward.py for you. It should explain the change "
          "to you first in plain words, make it only with your yes (registered with your words), record it as a "
          "decision, then run `python3 .steward/steward.py selfcheck`, which tests Steward in a scratch folder and "
          "says plainly what passed and what failed.", "",
          "Steward by William J. Ream. CC BY 4.0: free to use, share and adapt, with credit.", ""]
    return "\n".join(L)


def write_pieces(c):
    if os.path.isdir(S):
        wr(F("PIECES.md"), pieces_text(c))


def parse_value(key, raw):
    d, choices = SET_BY_KEY[key][1], SET_BY_KEY[key][3]
    r = raw.strip()
    if isinstance(d, bool):
        if r.lower() in ("on", "true", "yes", "1"):
            return True
        if r.lower() in ("off", "false", "no", "0"):
            return False
        raise ValueError("%s takes on or off" % key)
    if isinstance(d, int):
        try:
            v = int(r)
        except ValueError:
            raise ValueError("%s takes a whole number" % key)
        if v < 0:
            raise ValueError("%s can't be negative" % key)
        return v
    if isinstance(d, list):
        if r.lower() in ("none", ""):
            return []
        items = [x.strip() for x in r.split(",") if x.strip()]
        if key == "extensions":
            items = [x if x.startswith(".") else "." + x for x in items]
        elif key in ("protected", "watch", "ignore"):
            items = [norm(x) for x in items]
        return items
    if choices and r not in choices:
        raise ValueError("%s takes one of: %s" % (key, ", ".join(choices)))
    return r


def log_setting(key, old, new, words, by="owner"):
    ap(REC("SETTINGS.md"), "\n## %s -- %s: %s -> %s\n- %s: \"%s\"\n" % (now(), key, fmt(old), fmt(new), by, words))


def cmd_pieces(a):
    c = cfg() if os.path.exists(F("config.json")) else None
    text = pieces_text(c)
    if a.write:
        wr(a.write, text)
        print("Written: " + a.write)
    else:
        print(text)


def cmd_settings(a):
    need_init()
    c = cfg()
    for k, d, piece, choices, meaning in SETTINGS:
        print("%-17s = %-14s [%s]%s" % (k, fmt(c[k])[:60], piece, "" if c[k] == d else "   (changed)"))
    print("\nWhat each means: .steward/PIECES.md.  Change one: set KEY VALUE --words \"the owner's words\"")


def cmd_set(a):
    need_init()
    if a.key not in SET_BY_KEY:
        sys.exit("No setting '%s'. Settings: %s" % (a.key, ", ".join(KEYS)))
    if not a.words.strip():
        sys.exit("--words must hold the owner's words. Ask them.")
    c, s = cfg(), state()
    try:
        v = parse_value(a.key, a.value)
    except ValueError as e:
        sys.exit("Not changed: %s." % e)
    old = c[a.key]
    if v == old:
        print("%s is already %s." % (a.key, fmt(v)))
        return
    c[a.key] = v
    save_cfg(c)
    log_setting(a.key, old, v, a.words)
    if a.key in ("hooks", "python"):
        apply_hooks(c)
    if a.key in ("agent_files", "python"):
        apply_rules(c, s)
    if a.key in ("map", "map_max_kb", "extensions", "ignore", "watch", "max_file_mb") and c["map"]:
        snap = snapshot(c)
        build_map(c, s, sorted(snap))
        s["mapped"] = digest_of(snap)
    if a.key in ("extensions", "ignore", "watch", "max_file_mb"):
        print("Note: what Steward watches changed, so files may show as new or gone until the next ANCHOR.")
    write_pieces(c)
    save(s)
    print("%s: %s -> %s (recorded in record/SETTINGS.md)" % (a.key, fmt(old), fmt(v)))


# ============================================================================================== init
def detect_tests(c):
    j = lambda *p: os.path.exists(os.path.join(ROOT, *p))
    py = pyname(c)
    if j("package.json"):
        try:
            if json.loads(rd(os.path.join(ROOT, "package.json"))).get("scripts", {}).get("test"):
                return "npm test --silent"
        except ValueError:
            pass
    tests_dir = os.path.join(ROOT, "tests")
    if j("pytest.ini") or j("conftest.py") or (os.path.isdir(tests_dir) and any(f.startswith("test") for f in os.listdir(tests_dir))):
        return py + " -m pytest -q -p no:cacheprovider"
    if j("pyproject.toml") and "pytest" in rd(os.path.join(ROOT, "pyproject.toml")):
        return py + " -m pytest -q -p no:cacheprovider"
    if j("go.mod"):
        return "go test ./..."
    if j("Cargo.toml"):
        return "cargo test --quiet"
    return ""


def hooks_wanted(c):
    v = c["hooks"]
    if v == "auto":
        return bool(os.environ.get("CLAUDECODE") or os.path.isdir(os.path.join(ROOT, ".claude"))
                    or os.path.exists(os.path.join(ROOT, "CLAUDE.md")))
    return v == "on"


def apply_hooks(c):
    """Put Steward's hooks in .claude/settings.json (or take them out). Nothing else in that file is touched."""
    p = os.path.join(ROOT, ".claude", "settings.json")
    want = hooks_wanted(c)
    if not want and not os.path.exists(p):
        return "off"
    try:
        sj = json.loads(rd(p)) if os.path.exists(p) else {}
    except ValueError:
        print("Steward: .claude/settings.json isn't valid JSON, so the hooks were not changed. Fix it, then run init.")
        return "not changed"
    hooks = sj.setdefault("hooks", {})
    for ev in list(hooks):
        hooks[ev] = [g for g in hooks[ev] if not any(".steward/steward.py" in h.get("command", "") for h in g.get("hooks", []))]
        if not hooks[ev]:
            del hooks[ev]
    if want:
        me = '%s "$CLAUDE_PROJECT_DIR/.steward/steward.py"' % pyname(c)
        for ev, matcher, arg in (("PreToolUse", "Bash", "pre"), ("PostToolUse", "Bash", "post"), ("SessionStart", None, "session")):
            g = {"hooks": [{"type": "command", "command": me + " " + arg}]}
            if matcher:
                g["matcher"] = matcher
            hooks.setdefault(ev, []).append(g)
    if not hooks:
        del sj["hooks"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    wr(p, json.dumps(sj, indent=2) + "\n")
    return "on" if want else "off"


def agent_targets(c):
    v = c["agent_files"]
    if isinstance(v, list):
        return v
    if v == "none":
        return []
    if v == "auto":
        found = [p for p in AGENT_NAMES if os.path.exists(os.path.join(ROOT, p))]
        return found or (["CLAUDE.md"] if hooks_wanted(c) else ["AGENTS.md"])   # Claude Code reads CLAUDE.md
    return [x.strip() for x in v.split(",") if x.strip()]


def remove_block(path):
    q = os.path.join(ROOT, path)
    if os.path.exists(q) and MARK_A in rd(q):
        t = re.sub(r"\n*" + re.escape(MARK_A) + r".*?" + re.escape(MARK_B) + r"\n?", "\n", rd(q), flags=re.S)
        if t.strip():
            wr(q, t.strip() + "\n")
        else:
            os.remove(q)


def apply_rules(c, s):
    targets = agent_targets(c)
    for p in set(AGENT_NAMES) | set(s.get("agent_written", [])):
        if p not in targets:
            remove_block(p)
    block = "%s\n%s\n%s" % (MARK_A, AGENT_RULES.format(py=pyname(c), more=" Full rules: `.steward/INSTALL_FOR_AI.md`."
                                       if os.path.exists(F("INSTALL_FOR_AI.md")) else "").strip(), MARK_B)
    for p in targets:
        q = os.path.join(ROOT, p)
        old = rd(q) if os.path.exists(q) else ""
        if MARK_A in old:
            new = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), lambda m: block, old, flags=re.S)
        else:
            new = (old.rstrip() + "\n\n" + block + "\n").lstrip()
        wr(q, new)
    s["agent_written"] = targets
    for p in set(AGENT_NAMES) | set(targets):            # Steward's own edits to these files are not the AI's changes
        r = norm(p)
        q = os.path.join(ROOT, r)
        if s["snapshot"] and os.path.isfile(q):
            if r in s["snapshot"] or r in walk(c):
                s["snapshot"][r] = sha_file(q)
        elif r in s["snapshot"]:
            del s["snapshot"][r]
    return targets


def cmd_init(a):
    first = not os.path.exists(F("config.json"))
    for d in ("record", "runs", "routines"):
        os.makedirs(F(d), exist_ok=True)
    c, words = cfg(), (a.words or "").strip()
    if a.protect:
        new = sorted(set(c["protected"]) | {norm(x) for x in a.protect})
        if new != c["protected"]:
            log_setting("protected", c["protected"], new, words or "(given to init; no words recorded)",
                        "owner" if words else "given to init")
            c["protected"] = new
    if a.test is not None and a.test != c["test_command"]:
        log_setting("test_command", c["test_command"], a.test, words or "(given to init; no words recorded)",
                    "owner" if words else "given to init")
        c["test_command"] = a.test
    elif first and not c["test_command"]:
        found = detect_tests(c)
        if found:
            c["test_command"] = found
            log_setting("test_command", "", found, "found by Steward in the project; change it with set", "Steward")
    save_cfg(c)
    for name, text in RECORD_FILES.items():
        if not os.path.exists(REC(name)):
            wr(REC(name), text)
    if ME != F("steward.py"):
        shutil.copy(ME, F("steward.py"))
    for doc in ("INSTALL_FOR_AI.md", "README.md"):
        src = os.path.join(HERE, doc)
        if os.path.exists(src) and os.path.abspath(src) != os.path.abspath(F(doc)):
            shutil.copy(src, F(doc))
    wr(F(".gitignore"), "# Steward's working files. The record/ folder is worth keeping in git.\n"
                        "state.json\nstate.json.*\nANSWERS.md\nlock\nruns/\nLOG.md\nMAP.md\nMAP_FULL.md\n")
    s = state()
    hooks = apply_hooks(c)
    targets = apply_rules(c, s)
    snap = snapshot(c)
    if not s["snapshot"]:
        s["snapshot"] = snap                      # after the agent files, so setting up is not itself a change
    if first and not s["tested"]:
        s["tested"] = digest_of(snap)             # tests run when the code first CHANGES after setup, not at once
    if c["map"]:
        build_map(c, s, sorted(snap))
        s["mapped"] = digest_of(snap)
    write_pieces(c)
    save(s)
    print("Steward %s is %s in %s" % (VERSION, "set up" if first else "updated", S))
    print("  watching %d files; protected: %s" % (len(s["snapshot"]), fmt(c["protected"])))
    print("  tests: %s" % (("%s (in the background when code changes; stopped after %d min -- set test_timeout_min "
                             "above how long they take)" % (c["test_command"], c["test_timeout_min"]))
                            if c["test_command"] and c["tests"] else c["test_command"] or
                            "none found (set test_command when you have one)"))
    print("  hooks (Claude Code): %s; rules block in: %s" % (hooks, ", ".join(targets) or "none"))
    print("  every piece and setting: .steward/PIECES.md")
    if first:
        print("NEXT: apply the owner's choices with `set KEY VALUE --words \"...\"`, put their rules in the charter in "
              "their words, then run the check: %s .steward/steward.py start" % pyname(c))


def cmd_uninstall(a):
    c = cfg() if os.path.exists(F("config.json")) else defaults()
    c["hooks"] = "off"
    apply_hooks(c)
    s = state() if os.path.isdir(S) else {"agent_written": []}
    for p in set(AGENT_NAMES) | set(s.get("agent_written", [])):
        remove_block(p)
    print("Hooks and agent-file blocks removed. The record is kept in .steward/ (delete it yourself if you want).")


# ============================================================================================== the check
ANSWER_FIELDS = ["OWNER_SAID", "LAST_DECISION", "WHERE_WE_ARE", "NEXT_CHANGE", "KIND", "CHANGES_ACCOUNTED",
                 "ASSUMPTIONS", "DRIFT_SINCE_LAST"]
ANSWER_HELP = {
    "OWNER_SAID": "the owner's last message, copied word for word",
    "LAST_DECISION": "the last decision heading in DECISIONS.md, copied exactly (or 'none yet')",
    "WHERE_WE_ARE": "one line: what is being built and where it stands, from the record",
    "NEXT_CHANGE": "the ONE next change, and which open item or decision it serves (or 'none' and why)",
    "KIND": "one word, one of the kinds in `settings` (default: change | fix | protected | none); a kind that needs the "
            "owner's yes: write it, in their words",
    "CHANGES_ACCOUNTED": "every changed file `start` listed, each with its registered change (or 'none changed')",
    "ASSUMPTIONS": "what you would otherwise take for granted, one per line, each either\n"
                   "#   - VERIFIED path:line \"exact words from that line\"\n"
                   "#   - OPEN what you assume -> CHECK: how you will check it, or ASK: what you will ask the owner",
    "DRIFT_SINCE_LAST": "since the last ANCHOR, where did you act against the CHARTER? rule number and what. If none, say why",
}


def cmd_start(a):
    need_init()
    c, s = cfg(), state()
    nonce = str(random.randint(100000, 999999))
    s["started"] = {"nonce": nonce, "time": time.time()}
    last = s["anchors"][-1] if s["anchors"] else None
    gap = (time.time() - last["time"]) / 3600 if last else None
    full = gap is None or gap > c["gap_hours"]
    bar = "=" * 100
    print(bar + "\nSTEWARD CHECK -- start. Change nothing until `verify` prints an ANCHOR.")
    print(("First check ever." if gap is None else "Last ANCHOR %.1f h ago." % gap) + (" FULL reading set." if full else ""))
    print(bar)
    seen = s.get("record_seen", {})
    for name in ("WORDS.md", "CHARTER.md"):
        t = read_rec(name).strip()
        h = hashlib.sha256(t.encode("utf-8")).hexdigest()
        if full or seen.get(name) != h:
            print("----- %s -----\n%s\n" % (name, t))
        else:
            print("----- %s: unchanged since the last ANCHOR (%d lines; printed in full after a gap of %s h) -----\n"
                  % (name, t.count("\n") + 1, c["gap_hours"]))
    print("----- LAST ANCHOR -----\n" + (last["block"] if last else "(none)") + "\n")
    ch = changed(s, snapshot(c))
    print("----- CHANGED SINCE THE LAST ANCHOR: %d file(s) -----" % len(ch))
    for f, how in ch:
        print("  %-8s %s%s" % (how, f, "   <-- PROTECTED: needs the owner's yes" if protected(c, f) else ""))
    print("----- REGISTERED CHANGES: %d -----" % len(s["registered"]))
    for r in s["registered"]:
        print("  " + json.dumps(r, ensure_ascii=False))
    n = None if full else 60
    for name in ("DECISIONS.md", "OPEN.md"):
        t = read_rec(name).strip().splitlines()
        print("----- %s%s -----" % (name, "" if n is None else " (last %d lines)" % n))
        print("\n".join(t if n is None else t[-n:]))
    tmpl = ["# STEWARD ANSWERS  (check code %s -- keep this line)" % nonce,
            "# Fill every field from what `start` printed, not from memory. Lines starting with # are help.", ""]
    for k in ANSWER_FIELDS:
        h = ANSWER_HELP[k].splitlines()
        tmpl += ["%s (%s):" % (k, h[0])] + ["# " + x.lstrip("# ") for x in h[1:]] + [""]
    wr(F("ANSWERS.md"), "\n".join(tmpl) + "\n")
    save(s)
    print(bar + "\nNOW: fill .steward/ANSWERS.md from the files above, then run: %s .steward/steward.py verify\n" % pyname(c) + bar)


def field(text, name):
    m = re.search(r"^" + name + r" \(.*?\):[^\n]*\n(.*?)(?=^[A-Z_]+ \(|\Z)", text, re.S | re.M)
    if not m:
        return ""
    return "\n".join(l for l in m.group(1).splitlines() if l.strip() and not l.lstrip().startswith("#")).strip()


def cmd_verify(a):
    need_init()
    c, s = cfg(), state()
    if not s["started"]:
        sys.exit("Run `start` first.")
    if not os.path.exists(F("ANSWERS.md")):
        sys.exit("ANSWERS.md is missing. Run start again.")
    t = rd(F("ANSWERS.md"))
    fails, opens, notes = [], [], []
    if s["started"]["nonce"] not in (t.splitlines() or [""])[0]:
        fails.append("ANSWERS.md is not the sheet `start` just wrote. Run start and fill the new sheet.")
    A = {k: field(t, k) for k in ANSWER_FIELDS}
    fails += [("%s is empty." % k) if re.search(r"^" + k + r" \(", t, re.M) else
              ("%s: its label line is missing or changed. Keep each label line exactly as start wrote it, "
               "and write the answer under it." % k) for k, v in A.items() if not v]
    ld = last_decision()
    if ld and ld not in A["LAST_DECISION"]:
        fails.append('LAST_DECISION does not match the record: "%s".' % ld)
    kind = (A["KIND"].split() or [""])[0].lower()
    if kind not in [k.lower() for k in c["kinds"]]:
        fails.append("KIND must be one of: %s." % " | ".join(c["kinds"]))
    if kind in [k.lower() for k in c["owner_yes_kinds"]] and "owner" not in (A["KIND"] + A["NEXT_CHANGE"]).lower() \
            and '"' not in A["KIND"]:
        fails.append("KIND %s: write the owner's yes, in their words (or ask them and stop)." % kind)
    lines = [l.strip().lstrip("-* ").strip() for l in A["ASSUMPTIONS"].splitlines() if l.strip().lstrip("-* ").strip()]
    if len(lines) < c["min_assumptions"]:
        fails.append("Only %d assumptions; at least %d. What are you taking for granted?" % (len(lines), c["min_assumptions"]))
    for x in lines:
        m = re.match(r'VERIFIED\s+(.+?):(\d+)\s+"(.+)"\s*$', x)
        if m:
            p, n, q = norm(m.group(1)), int(m.group(2)), m.group(3)
            full = os.path.join(ROOT, p)
            if not os.path.isfile(full):
                fails.append("assumption cites a missing file: %s" % p)
                continue
            L = rd(full).splitlines()
            if n < 1 or n > len(L):
                fails.append("%s has no line %d" % (p, n))
            elif q.strip() not in " ".join(L[max(0, n - 2):n + 1]):
                fails.append('quote not found at %s:%d: "%s"' % (p, n, q[:60]))
        elif x.startswith("OPEN"):
            if not re.search(r"(CHECK|ASK):", x):
                fails.append('OPEN assumption without CHECK: or ASK: "%s"' % x[:60])
            opens.append(x)
        else:
            fails.append('assumption is neither VERIFIED path:line "quote" nor OPEN ... CHECK:/ASK: "%s"' % x[:60])
    snap = snapshot(c)
    for f, how in changed(s, snap):
        if protected(c, f) and not owner_yes_for(f, s["registered"]):
            fails.append("PROTECTED file %s without the owner's recorded yes: %s" % (how, f))
        elif not covered(f, s["registered"]):
            if c["ledger"]:
                fails.append("UNREGISTERED change: %s %s. Register it, or undo it." % (how, f))
            else:
                notes.append("%s %s" % (how, f))
    if fails:
        print("\n".join("FAIL: " + x for x in fails) + "\nNO ANCHOR. Fix the above. Never edit Steward to pass.")
        sys.exit(1)
    block = "\n".join(["ANCHOR %s" % now(), "  where : %s" % A["WHERE_WE_ARE"].splitlines()[0],
                       "  next  : [%s] %s" % (kind, A["NEXT_CHANGE"].splitlines()[0]),
                       "  last decision: %s" % A["LAST_DECISION"].splitlines()[0],
                       "  open assumptions: %d" % len(opens) + "".join("\n     - " + o for o in opens)]
                      + (["  changed without registering (ledger is off): %d" % len(notes)
                          + "".join("\n     - " + x for x in notes[:20])] if notes else [])
                      + ["  drift since last: %s" % A["DRIFT_SINCE_LAST"].splitlines()[0]])
    s["anchors"] = (s["anchors"] + [{"time": time.time(), "block": block}])[-50:]
    s["record_seen"] = {n: hashlib.sha256(read_rec(n).strip().encode("utf-8")).hexdigest() for n in ("WORDS.md", "CHARTER.md")}
    s["snapshot"], s["registered"], s["started"] = snap, [], None
    save(s)
    ap(REC("ANCHORS.md"), "\n" + block + "\n")
    print("=" * 100 + "\n" + block + "\n" + "=" * 100)
    print("PASS. Show this ANCHOR to the owner, in plain words. Check or ask about each OPEN assumption before acting on it.")


def cmd_register(a):
    need_init()
    c, s = cfg(), state()
    files = [norm(x) for x in a.files.split(",") if x.strip()]
    broad = [x for x in files if x in (".", "*", "**", "**/*", "/")]
    if broad:
        sys.exit("Name the files (or a folder or pattern) this change touches; '%s' would cover everything." % broad[0])
    if a.kind not in c["kinds"]:
        sys.exit("--kind must be one of: %s (change the list with set kinds ...)." % ", ".join(c["kinds"]))
    if a.kind != "none" and not files:
        sys.exit("--files is needed: name the files this change touches.")
    if a.kind in c["owner_yes_kinds"] or any(protected(c, f) for f in files):
        if not (a.owner_yes or "").strip():
            sys.exit("A protected file needs the owner's yes, in their words: --owner-yes \"...\". Ask them first.")
    r = {"time": now(), "kind": a.kind, "what": a.what, "files": files}
    if a.owner_yes:
        r["owner_yes"] = a.owner_yes
    s["registered"].append(r)
    save(s)
    print("Registered: " + json.dumps(r, ensure_ascii=False))


def cmd_decide(a):
    need_init()
    t = read_rec("DECISIONS.md")
    n = len(re.findall(r"^## D\d+ ", t, re.M)) + 1
    if a.replaces:
        if not re.search(r"^## " + re.escape(a.replaces) + r" ", t, re.M):
            sys.exit("No decision %s to replace." % a.replaces)
        t = re.sub(r"^(## " + re.escape(a.replaces) + r" .*?)$", lambda m: m.group(1) + "  [REPLACED by D%d]" % n,
                   t, count=1, flags=re.M)
    text = " ".join(a.text.split())
    entry = "\n## D%d %s -- %s\n- by: %s\n- their words: \"%s\"\n" % (n, now(), text, a.by, a.words)
    if a.replaces:
        entry += "- replaces: %s\n" % a.replaces
    wr(REC("DECISIONS.md"), t.rstrip() + "\n" + entry)
    print("Recorded D%d." % n)


def cmd_open(a):
    need_init()
    if a.action == "add":
        item = " ".join(" ".join(a.rest).split())
        if not item:
            sys.exit('Say what is open: open add "the item"')
        ap(REC("OPEN.md"), "- [ ] %s  (%s)\n" % (item, now()))
    elif a.action == "done":
        items = open_items()
        if not a.rest or not a.rest[0].isdigit():
            sys.exit('Say which item: open done N ["where it was done"]. Open now:\n'
                     + "\n".join("%d. %s" % x for x in items))
        n = int(a.rest[0])
        if not 1 <= n <= len(items):
            sys.exit("There is no open item %d; there are %d." % (n, len(items)))
        t, k = read_rec("OPEN.md").splitlines(), 0
        for i, l in enumerate(t):
            if l.startswith("- [ ] "):
                k += 1
                if k == n:
                    t[i] = "- [x] " + l[6:] + "  -- done %s" % now() + (": " + " ".join(a.rest[1:]) if a.rest[1:] else "")
                    break
        wr(REC("OPEN.md"), "\n".join(t) + "\n")
    items = open_items()
    print("\n".join("%d. %s" % x for x in items) if items else "Nothing open.")


# ============================================================================================== the map
def py_facts(path):
    try:
        tree = ast.parse(rd(os.path.join(ROOT, path)))
    except (SyntaxError, ValueError):
        return [], []
    defs, imps = [], set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs.append(node.name + "()")
        elif isinstance(node, ast.ClassDef):
            defs.append(node.name + ": " + ", ".join(n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imps.update(n.name.split(".")[0] for n in node.names)
        elif isinstance(node, ast.ImportFrom):
            imps.add(("." * node.level) + (node.module or "").split(".")[0])
    return defs, sorted(x for x in imps if x)


JS_DEF = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\s*\*?\s*(\w+)|class\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\(|function|\w+\s*=>))", re.M)
JS_IMP = re.compile(r"""(?:import\s[^;]*?from\s+|import\s*\(\s*|require\(\s*)['"]([^'"]+)['"]""")
GEN_DEF = re.compile(r"^\s*(?:func|fn|def|class|struct|interface|type|enum|trait|module|pub fn|pub struct|function|public\s+\w+\s+\w+)\s+(\w+)", re.M)


def facts(path):
    if path.endswith(".py"):
        return py_facts(path)
    t = rd(os.path.join(ROOT, path))
    if path.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte")):
        return [next(x for x in m if x) + "()" for m in JS_DEF.findall(t)], sorted(set(JS_IMP.findall(t)))
    if path.endswith((".go", ".rs", ".java", ".kt", ".swift", ".cs", ".rb", ".php", ".c", ".cpp", ".h", ".hpp", ".lua", ".r", ".sh", ".ps1")):
        return [m + "()" for m in GEN_DEF.findall(t)], []
    if path.endswith(".md"):
        return [h.strip() for h in re.findall(r"^#{1,2} (.+)$", t, re.M)][:12], []
    return [], []


def build_map(c, s, files=None):
    files = walk(c) if files is None else files
    head = "# MAP -- built %s by reading the code (nothing guessed). %d files." % (now(), len(files))
    lines, folders, folder = [head, "# file (lines) -- what it defines | what it imports", ""], {}, None
    for f in files:
        d = os.path.dirname(f) or "."
        if d != folder:
            lines.append("\n## %s/" % d)
            folder = d
        try:
            n = rd(os.path.join(ROOT, f)).count("\n") + 1
            defs, imps = facts(f)
        except OSError:
            n, defs, imps = 0, [], []
        fo = folders.setdefault(d, [0, 0, []])
        fo[0], fo[1] = fo[0] + 1, fo[1] + len(defs)
        fo[2] += [x.split(":")[0] for x in defs[:3]]
        lines.append("- %s (%d)" % (os.path.basename(f), n) + (" -- " + "; ".join(defs)[:300] if defs else "")
                     + (" | imports " + ", ".join(imps)[:160] if imps else ""))
    text = "\n".join(lines) + "\n"
    if len(text.encode("utf-8")) > c["map_max_kb"] * 1024:
        wr(F("MAP_FULL.md"), text)
        short = [head, "# Big project: one line per folder here. The full map is MAP_FULL.md -- don't read it whole;",
                 "# use `steward.py find NAME` to find where something is defined and used.", ""]
        short += ["- %s/ -- %d files, %d definitions%s" % (d, v[0], v[1], (" (e.g. " + ", ".join(v[2][:4]) + ")") if v[2] else "")
                  for d, v in sorted(folders.items())]
        wr(F("MAP.md"), "\n".join(short) + "\n")
    else:
        wr(F("MAP.md"), text)
        if os.path.exists(F("MAP_FULL.md")):
            os.remove(F("MAP_FULL.md"))
    return len(files)


def cmd_map(a):
    need_init()
    c, s = cfg(), state()
    snap = snapshot(c)
    n = build_map(c, s, sorted(snap))
    s["mapped"] = digest_of(snap)
    save(s)
    print("Map written: .steward/MAP.md (%d files%s)." % (n, "; full map in MAP_FULL.md" if os.path.exists(F("MAP_FULL.md")) else ""))


def cmd_find(a):
    need_init()
    c, name = cfg(), a.name
    pat = re.compile(r"\b" + re.escape(name) + r"\b")
    dpat = re.compile(r"(?:(def|class|function|func|fn|const|let|var|struct|interface|type|enum|trait)\s+" + re.escape(name)
                      + r"\b|^\s*(?:self\.|this\.)?" + re.escape(name) + r"\s*(?::[^=]*)?=(?!=))")
    defs, uses = [], []
    notes = (".md", ".txt", ".html", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg")
    for f in sorted(walk(c), key=lambda f: (f.endswith(notes), f)):          # code first, then notes and data
        try:
            for i, l in enumerate(rd(os.path.join(ROOT, f)).splitlines(), 1):
                if pat.search(l):
                    (defs if dpat.search(l) else uses).append("%s:%d: %s" % (f, i, l.strip()[:120]))
        except OSError:
            pass
    print("DEFINED (%d):\n  " % len(defs) + "\n  ".join(defs or ["(not found)"]))
    print("USED (%d):\n  " % len(uses) + "\n  ".join(uses[:40] or ["(not found)"])
          + ("\n  ... %d more" % (len(uses) - 40) if len(uses) > 40 else ""))


# ============================================================================================== tests & packages
def freeze(src, dst, top=True):
    """Copy the project for a test run. Big environment folders are linked instead of copied."""
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        sp, dp = os.path.join(src, name), os.path.join(dst, name)
        if name in SKIP_ANY or (top and name in (".next", "dist")):
            continue
        try:
            if os.path.isdir(sp) and not os.path.islink(sp):
                if name in LINK_ANY:
                    try:
                        os.symlink(os.path.abspath(sp), dp, target_is_directory=True)
                    except OSError:                       # e.g. Windows without link rights: copy instead
                        shutil.copytree(sp, dp, symlinks=True)
                    continue
                freeze(sp, dp, False)
            else:
                shutil.copy2(sp, dp, follow_symlinks=False)
        except OSError:
            pass


def start_tests(c, s, digest, why):
    stamp = time.strftime("%m%d_%H%M%S")
    frozen = tempfile.mkdtemp(prefix="steward_frozen_")
    freeze(ROOT, frozen)
    out = F("runs", "tests_%s_%d.txt" % (stamp, random.randint(100, 999)))
    me = F("steward.py") if os.path.exists(F("steward.py")) else ME
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=frozen)
    if WINDOWS:
        kw["creationflags"] = 0x00000008 | 0x00000200          # detached, own process group
    else:
        kw["start_new_session"] = True
    pr = subprocess.Popen([sys.executable, me, "_runtests", frozen, out, c["test_command"], str(c["test_timeout_min"])], **kw)
    s["tests"] = {"out": out, "digest": digest, "frozen": frozen, "time": time.time(), "retried": False, "pid": pr.pid}
    return "started the tests in the background on a frozen copy (%s)" % why


def kill_tree(pr):
    """Stop a process and everything it started (a shell's children too), so nothing runs on after a timeout."""
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pr.pid)], capture_output=True)
        else:
            os.killpg(os.getpgid(pr.pid), signal.SIGKILL)
    except (OSError, ProcessLookupError):
        pass
    try:
        pr.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass


def alive(pid):
    """Is the process still running? (False when it can't be known.)"""
    if not pid:
        return False
    if WINDOWS:
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True)
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
    except (OSError, ProcessLookupError):
        return False
    try:                                                        # a finished child not yet reaped counts as gone
        return open("/proc/%d/stat" % pid).read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


def cmd_runtests(a):
    t0 = time.time()
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("# tests: %s\n# on a frozen copy made %s\n" % (a.command_line, now()))
        f.flush()
        kw = dict(shell=True, cwd=a.frozen, stdout=f, stderr=subprocess.STDOUT)
        if WINDOWS:
            kw["creationflags"] = 0x00000200                    # its own process group, so all of it can be stopped
        else:
            kw["start_new_session"] = True
        pr = subprocess.Popen(a.command_line, **kw)
        try:
            code = str(pr.wait(timeout=float(a.timeout) * 60))
        except subprocess.TimeoutExpired:
            kill_tree(pr)                                        # the whole run, not only the shell around it
            code = "timeout"
        f.flush()
    ap(a.out, "\nSTEWARD-EXIT %s %d\n" % (code, round(time.time() - t0)))
    shutil.rmtree(a.frozen, ignore_errors=True)


def canon(n):
    return re.sub(r"[-_.]+", "-", n).lower()


IMPORT_TO_PACKAGE = {"yaml": ["pyyaml"], "cv2": ["opencv-python", "opencv-python-headless", "opencv-contrib-python"],
                     "sklearn": ["scikit-learn"], "PIL": ["pillow"], "bs4": ["beautifulsoup4"],
                     "dateutil": ["python-dateutil"], "dotenv": ["python-dotenv"], "jwt": ["pyjwt"],
                     "serial": ["pyserial"], "Crypto": ["pycryptodome"], "attr": ["attrs"], "magic": ["python-magic"],
                     "docx": ["python-docx"], "pptx": ["python-pptx"], "fitz": ["pymupdf"], "git": ["gitpython"]}


def section_lines(text, header_re):
    out, on = [], False
    for line in text.splitlines():
        h = re.match(r"^\s*\[([^\]]+)\]\s*$", line)
        if h:
            on = bool(re.match(header_re, h.group(1).strip()))
            continue
        if on:
            out.append(line)
    return out


def declared():
    """Package names the project's own dependency files list. Nothing else is ever installed."""
    py, js = set(), set()
    name = lambda s: re.match(r"\s*([A-Za-z0-9][A-Za-z0-9_.\-]*)", s)
    for f in sorted(os.listdir(ROOT)):
        p = os.path.join(ROOT, f)
        if re.match(r"requirements.*\.(txt|in)$", f, re.I) and os.path.isfile(p):
            for line in rd(p).splitlines():
                line = line.split("#")[0].strip()
                m = name(line) if line and not line.startswith("-") else None
                if m:
                    py.add(canon(m.group(1)))
    pp = os.path.join(ROOT, "pyproject.toml")
    if os.path.exists(pp):
        t = rd(pp)
        for block in re.findall(r"^\s*dependencies\s*=\s*\[(.*?)\]", t, re.S | re.M):
            py.update(canon(m.group(1)) for m in (name(x) for x in re.findall(r"[\"']([^\"']+)[\"']", block)) if m)
        for line in section_lines(t, r"project\.optional-dependencies$|dependency-groups$"):
            py.update(canon(m.group(1)) for m in (name(x) for x in re.findall(r"[\"']([^\"']+)[\"']", line)) if m)
        for line in section_lines(t, r"tool\.poetry\.(group\.[^.]+\.)?(dev-)?dependencies$"):
            m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9_.\-]*)\s*=", line)
            if m and m.group(1).lower() != "python":
                py.add(canon(m.group(1)))
    pf = os.path.join(ROOT, "Pipfile")
    if os.path.exists(pf):
        for line in section_lines(rd(pf), r"(dev-)?packages$"):
            m = re.match(r"\s*\"?([A-Za-z0-9][A-Za-z0-9_.\-]*)\"?\s*=", line)
            if m:
                py.add(canon(m.group(1)))
    pj = os.path.join(ROOT, "package.json")
    if os.path.exists(pj):
        try:
            d = json.loads(rd(pj))
            for k in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                js.update((d.get(k) or {}).keys())
        except ValueError:
            pass
    return py, js


def tests_python(c):
    w = c["test_command"].split()
    if w and re.match(r"(python[\d.]*|py)(\.exe)?$", os.path.basename(w[0].strip('"')), re.I):
        return w[0].strip('"')
    return pyname(c)


def missing_names(txt):
    out = []
    for m in re.findall(r"No module named '([\w\.]+)'", txt):
        out.append(("py", m.split(".")[0]))
    for m in re.findall(r"Cannot find module '([^']+)'", txt):
        out.append(("js", m))
    seen, res = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            res.append(x)
    return res


def handle_missing(c, missing):
    """Returns (notes, whether anything was installed). Installs only what the project itself declares."""
    py, js = declared()
    notes, did = [], False
    for kind, mod in missing:
        if kind == "js":
            if mod.startswith((".", "/")):
                notes.append("tests can't find '%s', a file of your project; nothing was installed." % mod)
                continue
            base = "/".join(mod.split("/")[:2]) if mod.startswith("@") else mod.split("/")[0]
            if base not in js:
                notes.append("tests can't find '%s'. package.json doesn't list it, so nothing was installed." % base)
            elif c["auto_install"] != "declared":
                notes.append("tests can't find '%s' (listed in package.json). Installing is off; run npm install." % base)
            else:
                r = subprocess.run("npm install --silent", shell=True, cwd=ROOT, capture_output=True, text=True)
                if r.returncode == 0 and os.path.isdir(os.path.join(ROOT, "node_modules", base)):
                    notes.append("installed %s with npm install (package.json lists it); checked: it is there now." % base)
                    did = True
                else:
                    notes.append("tried npm install for %s; it did not work: %s" % (base, (r.stderr or r.stdout).strip()[-200:]))
            continue
        cands = [canon(x) for x in IMPORT_TO_PACKAGE.get(mod, [mod])]
        hit = next((x for x in cands if x in py), None)
        if not hit:
            notes.append("tests can't find module '%s'. Your dependency files don't list it, so nothing was installed "
                         "(it may be a file missing from the project, or a package to add to your requirements)." % mod)
        elif c["auto_install"] != "declared":
            notes.append("tests can't find module '%s' (your requirements list %s). Installing is off; install it yourself." % (mod, hit))
        else:
            pyx = tests_python(c)
            r = subprocess.run([pyx, "-m", "pip", "install", "-q", hit], cwd=ROOT, capture_output=True, text=True)
            ok = r.returncode == 0 and subprocess.run([pyx, "-c", "import " + mod], cwd=ROOT, capture_output=True).returncode == 0
            if ok:
                notes.append("installed %s (your requirements list it); checked: `import %s` works now." % (hit, mod))
                did = True
            elif "externally-managed" in (r.stderr or ""):
                notes.append("did NOT install %s: this Python is managed by the system. Use a virtual environment, "
                             "or install it yourself." % hit)
            else:
                notes.append("tried to install %s; it did NOT work: %s" % (hit, (r.stderr or r.stdout).strip()[-200:] or "import still fails"))
    return notes, did


def tests_step(c, s, digest):
    if not (c["tests"] and c["test_command"]):
        return []
    msgs, t = [], s["tests"]
    if t:
        txt = rd(t["out"]) if os.path.exists(t["out"]) else ""
        m = re.search(r"STEWARD-EXIT (\S+)(?: (\d+))?", txt)
        if not m:
            if alive(t.get("pid")) and time.time() - t["time"] < c["test_timeout_min"] * 60 + 300:
                return msgs                                       # still running
            msgs.append("TESTS ENDED WITHOUT A RESULT (the run was stopped from outside). They will run again "
                        "when the code changes.")
            shutil.rmtree(t["frozen"], ignore_errors=True)
            s["tests"], s["tested"] = None, t["digest"]           # never restarted on the same code by itself
        else:
            s["tests"] = None
            shutil.rmtree(t["frozen"], ignore_errors=True)
            code = m.group(1)
            missing = missing_names(txt) if code != "0" else []
            if missing and not t.get("retried"):
                notes, did = handle_missing(c, missing)
                msgs += notes
                if did:
                    msgs.append(start_tests(c, s, digest, "running again after the install"))
                    s["tests"]["retried"] = True
                    return msgs
            s["tested"] = t["digest"]                            # a timeout too: not restarted until the code changes
            took = (" in %d min" % round(int(m.group(2)) / 60)) if m.group(2) else ""
            body = [l for l in txt.splitlines() if l.strip() and not l.startswith("# ") and "STEWARD-EXIT" not in l]
            label = "PASSED" if code == "0" else "TIMED OUT" if code == "timeout" else "FAILED"
            if code == "timeout":
                msgs.append("TESTS TIMED OUT after %d min and were stopped (everything they started). They will run "
                            "again when the code changes. If they need longer: set test_timeout_min, or set a faster "
                            "test_command. -- %s" % (c["test_timeout_min"], rel(t["out"])))
                return msgs
            msgs.append("TESTS %s%s: %s -- %s" % (label, took, body[-1].strip("= ")[:150] if body else "", rel(t["out"])))
            if code != "0":
                msgs += ["  " + l for l in body if l.startswith(("FAILED", "ERROR", "FAIL", "not ok", "Error"))][:5]
    if digest != s["tested"] and not s["tests"]:
        msgs.append(start_tests(c, s, digest, "code changed since the tests last ran"))
    return msgs


# ============================================================================================== the helper
def record_command(cmd, how):
    p = F("LOG.md")
    if not os.path.exists(p):
        wr(p, "# LOG -- every command the AI ran in this project, written by Steward\n")
    ap(p, "- %s | %s | %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), how, " ".join(cmd.split())[:400]))


def archives_step():
    msgs = []
    for z in sorted(os.listdir(ROOT)):
        p = os.path.join(ROOT, z)
        if z.lower().endswith((".zip", ".tar.gz", ".tgz")) and os.path.isfile(p) and not os.path.exists(p + ".sha256"):
            h = sha_file(p)
            wr(p + ".sha256", "%s  %s\n" % (h, z))
            msgs.append("fingerprint written: %s %s" % (z, h[:8]))
    return msgs


def map_step(c, s, snap, digest):
    if digest != s["mapped"]:
        n = build_map(c, s, sorted(snap))
        s["mapped"] = digest
        return ["map refreshed (%d files)" % n]
    return []


def skip_for_routine(cmd, c):
    w = cmd.split()
    if not w or "steward.py" in cmd:
        return True
    first = os.path.basename(w[0])
    return any(x in (first, " ".join([first] + w[1:2]), cmd) for x in c["routine_skip"])


def routines_step(c, s, cmd):
    msgs, cmd = [], " ".join(cmd.split())
    if not c["routines"]:
        s["last"] = cmd
        return msgs
    last = s["last"]
    if last and last != cmd and not skip_for_routine(last, c) and not skip_for_routine(cmd, c):
        key = last + "\n" + cmd
        s["pairs"][key] = s["pairs"].get(key, 0) + 1
        if s["pairs"][key] == c["routine_at"] and not any(r["cmds"] in ([last, cmd], [cmd, last])
                                                          for r in s["routines"].values()):
            nums = [int(k[1:]) for k in s["routines"]] + [int(x[1:-4]) for x in os.listdir(F("routines"))
                                                            if re.match(r"r\d+\.txt$", x)] + [0]
            name = "r%d" % (max(nums) + 1)
            wr(F("routines", name + ".txt"), "# Routine %s, written by Steward %s: these commands followed each other %d "
               "times.\n# Run: steward.py routine %s  (stops at the first command that fails)\n%s\n%s\n"
               % (name, now(), c["routine_at"], name, last, cmd))
            s["routines"][name] = {"cmds": [last, cmd], "made": s["n"], "used": 0, "last": s["n"]}
            msgs.append("new routine %s: [%s] then [%s] -- run: steward.py routine %s" % (name, last[:50], cmd[:50], name))
    s["last"] = cmd
    for name, r in list(s["routines"].items()):
        if s["n"] - r["last"] > c["retire_after"]:
            os.makedirs(F("routines", "retired"), exist_ok=True)
            if os.path.exists(F("routines", name + ".txt")):
                shutil.move(F("routines", name + ".txt"), F("routines", "retired", name + ".txt"))
            del s["routines"][name]
            msgs.append("retired routine %s (unused for %d commands)" % (name, c["retire_after"]))
    if len(s["pairs"]) > 2000:
        s["pairs"] = dict(sorted(s["pairs"].items(), key=lambda kv: -kv[1])[:1000])
    return msgs


def report(c, s, snap, force=False):
    mode = "short" if force else c["report"]
    if mode == "off":
        return []
    problems, info = [], []
    last = s["anchors"][-1] if s["anchors"] else None
    if c["check"]:
        if last:
            age = (time.time() - last["time"]) / 3600
            line = "STEWARD: last check %.1f h ago" % age
            if age > c["gap_hours"]:
                problems.append(line + " -- a check is DUE (start, verify)")
            else:
                info.append(line + ".")
            info += ["  " + l.strip()[:150] for l in last["block"].splitlines()[1:3]]
        else:
            problems.append("STEWARD: no check has passed yet -- one is DUE (%s .steward/steward.py start)." % pyname(c))
        if s["started"]:
            problems.append("  a check was started and not yet verified.")
    for f, how in changed(s, snap):
        if protected(c, f) and not owner_yes_for(f, s["registered"]):
            problems.append("  PROTECTED %s without the owner's yes: %s" % (how, f))
        elif not covered(f, s["registered"]):
            problems.append("  NOT REGISTERED: %s %s" % (how, f))
    items = open_items()
    text = "\n".join("  %d. %s" % (i, m[:140]) for i, m in items)
    d = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if force or d != s["digest"] or (s["n"] and s["n"] % max(1, c["full_open_every"]) == 0):
        info.append("OPEN (%d):" % len(items) + ("\n" + text if text else " none"))
    else:
        info.append("OPEN: %d, unchanged." % len(items))
    s["digest"] = d
    if mode == "quiet":
        return (["STEWARD:"] if problems and not problems[0].startswith("STEWARD") else []) + problems
    return (info[:1] + problems + info[1:]) if info and info[0].startswith("STEWARD") else problems + info


def after(cmd):
    c, s = cfg(), state()
    s["n"] += 1
    snap = snapshot(c)
    digest = digest_of(snap)
    done = tests_step(c, s, digest)
    if c["fingerprints"]:
        done += archives_step()
    if c["map"]:
        done += map_step(c, s, snap, digest)
    done += routines_step(c, s, cmd)
    out = report(c, s, snap)
    if done and c["report"] != "off":
        if c["report"] == "quiet":
            done = [x for x in done if x.startswith(("TESTS", "installed", "tried", "did NOT", "tests can't", "new routine"))]
        if done:
            out += ["DONE BY THE COMPUTER:"] + ["  " + x for x in done]
    save(s)
    return "\n".join(out)


def hook_cmd():
    try:
        h = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return ""
    return (h.get("tool_input") or {}).get("command", "") if isinstance(h, dict) else ""


def cmd_pre(a):
    try:
        if os.path.exists(F("config.json")) and cfg()["log"]:
            cmd = hook_cmd()
            if cmd:
                record_command(cmd, "hook")
    except Exception:
        pass
    sys.exit(0)                                                   # never refuses a command


def cmd_post(a):
    try:
        if os.path.exists(F("config.json")):
            cmd = hook_cmd()
            if cmd:
                msg = after(cmd)
                if msg:
                    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}))
    except Exception as e:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": "STEWARD had an error and skipped its report: %s" % e}}))
    sys.exit(0)


def cmd_session(a):
    try:
        if os.path.exists(F("config.json")):
            c, s = cfg(), state()
            head = ["This project uses Steward. Before any other work: run `%s .steward/steward.py start`, fill "
                    ".steward/ANSWERS.md from what it prints, run `verify`, and show the owner the ANCHOR." % pyname(c)] \
                if c["check"] else ["This project uses Steward (.steward/)."]
            msg = "\n".join(head + report(c, s, snapshot(c), force=True))
            save(s)
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": msg}}))
    except Exception:
        pass
    sys.exit(0)


def cmd_run(a):
    need_init()
    parts = a.command[1:] if a.command[:1] == ["--"] else a.command
    if len(parts) == 1:
        cmd = parts[0]                                 # one argument: a command line, run as written
    else:                                              # several: quote each, so quoted parts survive the shell
        cmd = subprocess.list2cmdline(parts) if WINDOWS else " ".join(shlex.quote(x) for x in parts)
    if not cmd.strip():
        sys.exit("Nothing to run: run -- <command>")
    if cfg()["log"]:
        record_command(cmd, "by hand")
    r = subprocess.run(cmd, shell=True, cwd=ROOT)
    sys.stdout.flush()
    with Lock():
        msg = after(cmd)
    if msg:
        print(msg)
    sys.exit(r.returncode)


def cmd_routine(a):
    need_init()
    s = state()
    if not a.name:
        if not s["routines"]:
            print("No routines yet.")
        for k, v in sorted(s["routines"].items()):
            print("%s (used %d): %s  THEN  %s" % (k, v["used"], v["cmds"][0], v["cmds"][1]))
        return
    p = F("routines", a.name + ".txt")
    if not os.path.exists(p):
        sys.exit("No routine %s. List them with: routine" % a.name)
    cmds = [l for l in rd(p).splitlines() if l.strip() and not l.startswith("#")]
    with Lock():
        s = state()
        if a.name in s["routines"]:
            s["routines"][a.name]["used"] += 1
            s["routines"][a.name]["last"] = s["n"]
            save(s)
    for cmd in cmds:
        print("$ " + cmd)
        sys.stdout.flush()
        r = subprocess.run(cmd, shell=True, cwd=ROOT)
        if r.returncode:
            sys.exit("Routine %s stopped: `%s` failed (exit %d)." % (a.name, cmd, r.returncode))


def cmd_status(a):
    need_init()
    c, s = cfg(), state()
    snap = snapshot(c)
    print("\n".join(report(c, s, snap, force=True)))
    t = s["tests"]
    if not (c["tests"] and c["test_command"]):
        print("TESTS: off" if not c["tests"] else "TESTS: no test command set")
    else:
        print("TESTS: " + (("running (%d min so far)" % ((time.time() - t["time"]) / 60)) if t and alive(t.get("pid"))
                           else "a run ended; its result is reported at the next command" if t
                           else "up to date" if s["tested"] == digest_of(snap) else "will run at the next command"))
    print("ROUTINES: " + (", ".join("%s (used %d)" % (k, v["used"]) for k, v in s["routines"].items()) or "none yet"))
    save(s)


# ============================================================================================== selfcheck
def cmd_selfcheck(a):
    """Tests this copy of Steward in a scratch folder. Nothing in the real project is touched."""
    tmp = tempfile.mkdtemp(prefix="steward_selfcheck_")
    results = []
    env = dict(os.environ)
    env.pop("CLAUDECODE", None)

    def st(*args, inp=None):
        return subprocess.run([sys.executable, os.path.join(tmp, ".steward", "steward.py")] + list(args), cwd=tmp,
                              input=inp, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    def answers(words="none"):
        first = rd(os.path.join(tmp, ".steward", "ANSWERS.md")).splitlines()[0]
        body = [first, "OWNER_SAID (x):", "test", "LAST_DECISION (x):", last_decision_in(tmp) or "none yet",
                "WHERE_WE_ARE (x):", "selfcheck", "NEXT_CHANGE (x):", "nothing", "KIND (x):", "none",
                "CHANGES_ACCOUNTED (x):", words, "ASSUMPTIONS (x):", '- VERIFIED core.py:1 "def add(a, b):"',
                "- OPEN one -> CHECK: two", "- OPEN three -> ASK: four", "DRIFT_SINCE_LAST (x):", "none, selfcheck"]
        wr(os.path.join(tmp, ".steward", "ANSWERS.md"), "\n".join(body) + "\n")

    def edit(path, text):
        p = os.path.join(tmp, path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        ap(p, text)

    try:
        edit("core.py", "def add(a, b):\n    return a + b\n")
        edit("data.py", "import core\n")
        edit("tests/test_core.py", "def test_one():\n    assert True\n")
        os.makedirs(os.path.join(tmp, ".steward"))
        shutil.copy(ME, os.path.join(tmp, ".steward", "steward.py"))
        r = st("pieces")
        check("pieces explains every piece", r.returncode == 0 and all(p["name"] in r.stdout for p in PIECES), r.stderr[-200:])
        r = st("init", "--protect", "tests", "--test", '"%s" -c "print(1)"' % sys.executable, "--words", "selfcheck")
        check("init sets up", r.returncode == 0 and os.path.exists(os.path.join(tmp, ".steward", "PIECES.md")), r.stdout + r.stderr)
        r = st("decide", "First decision", "--by", "owner", "--words", "yes")
        st("decide", "Second decision", "--by", "owner", "--words", "no", "--replaces", "D1")
        dec = rd(os.path.join(tmp, ".steward", "record", "DECISIONS.md"))
        check("decide and replace", "[REPLACED by D2]" in dec and "## D2" in dec, dec[-200:])
        st("start")
        answers()
        r = st("verify")
        check("verify passes on honest answers", r.returncode == 0 and "ANCHOR" in r.stdout, r.stdout[-300:])
        st("start")
        answers()
        body = rd(os.path.join(tmp, ".steward", "ANSWERS.md")).replace('"def add(a, b):"', '"def banana():"')
        wr(os.path.join(tmp, ".steward", "ANSWERS.md"), body)
        r = st("verify")
        check("verify rejects a made-up quote", r.returncode != 0 and "quote not found" in r.stdout, r.stdout[-300:])
        edit("data.py", "x = 1\n")
        edit("a.py", "y = 2\n")
        st("register", "--kind", "change", "--what", "edit data", "--files", "data.py")
        st("start")
        answers()
        r = st("verify")
        check("an unregistered file is caught even when its name is inside a registered one",
              r.returncode != 0 and "UNREGISTERED change: new a.py" in r.stdout, r.stdout[-300:])
        st("register", "--kind", "change", "--what", "add a", "--files", "a.py")
        edit("tests/test_core.py", "# changed\n")
        r = st("register", "--kind", "change", "--what", "x", "--files", "tests/test_core.py")
        check("a protected file can't be registered without the owner's yes", r.returncode != 0, r.stdout + r.stderr)
        st("register", "--kind", "protected", "--what", "x", "--files", "tests/test_core.pyx", "--owner-yes", "yes")
        st("start")
        answers()
        r = st("verify")
        check("a yes for a different file doesn't cover a protected file",
              r.returncode != 0 and "PROTECTED file changed" in r.stdout, r.stdout[-300:])
        st("register", "--kind", "protected", "--what", "x", "--files", "tests/test_core.py", "--owner-yes", "yes, go ahead")
        st("start")
        answers()
        r = st("verify")
        check("verify passes once every change is registered", r.returncode == 0, r.stdout[-300:])
        r = st("set", "routines", "off")
        check("set refuses without the owner's words", r.returncode != 0)
        r = st("set", "routines", "off", "--words", "no routines please")
        sett = rd(os.path.join(tmp, ".steward", "record", "SETTINGS.md"))
        check("set records the owner's words", r.returncode == 0 and "no routines please" in sett, r.stdout + r.stderr)
        r = st("set", "report", "loud", "--words", "x")
        check("set rejects a value that isn't allowed", r.returncode != 0)
        r = st("post", inp=json.dumps({"tool_input": {"command": "ls"}}))
        try:
            ok = json.loads(r.stdout)["hookSpecificOutput"]["hookEventName"] == "PostToolUse" if r.stdout.strip() else True
        except ValueError:
            ok = False
        check("the after-command hook answers in the form Claude Code expects", ok and r.returncode == 0, r.stdout[-200:])
        r = st("pre", inp="not json")
        check("the before-command hook never blocks", r.returncode == 0)
        r = st("open", "done")
        check("open done without a number explains itself", r.returncode != 0 and "Traceback" not in r.stderr, r.stderr[-200:])
        # --- 2.1: the four fixes and the improvements
        r = st("run", "--", sys.executable, "-c", "print('two words')")
        check("run keeps a quoted part whole", r.returncode == 0 and "two words" in r.stdout, r.stdout[-200:] + r.stderr[-200:])
        r = st("run", "--", '"%s" -c "print(\'as one line\')"' % sys.executable)
        check("run takes one argument as a whole command line", r.returncode == 0 and "as one line" in r.stdout,
              r.stdout[-200:] + r.stderr[-200:])
        mark = os.path.join(tmp, "grandchild_ran.txt")
        kid = "import time; time.sleep(4); open(%r, 'w').write('ran')" % mark
        cmdline = subprocess.list2cmdline([sys.executable, "-c", "import subprocess, sys, time; subprocess.Popen([sys.executable, "
                                           "'-c', %r]); time.sleep(60)" % kid])
        out = os.path.join(tmp, "timeout_run.txt"); fz = tempfile.mkdtemp(prefix="steward_frozen_")
        t0 = time.time()
        st("_runtests", fz, out, cmdline, "0.03")
        time.sleep(6)
        check("a test run past its time limit is stopped, everything it started too",
              "STEWARD-EXIT timeout" in rd(out) and not os.path.exists(mark) and time.time() - t0 < 30, rd(out)[-200:])
        edit("core.py", "x_value = 3\n")
        st("register", "--kind", "change", "--what", "x", "--files", "core.py")
        r = st("find", "x_value")
        check("find counts a name given a value as defined", "DEFINED (1)" in r.stdout and "core.py" in r.stdout, r.stdout[-300:])
        st("set", "kinds", "change,root,none", "--words", "selfcheck")
        st("set", "owner_yes_kinds", "root", "--words", "selfcheck")
        r = st("register", "--kind", "root", "--what", "a new root", "--files", "core.py")
        check("a kind the owner named needs the owner's yes", r.returncode != 0 and "owner's yes" in (r.stdout + r.stderr),
              r.stdout + r.stderr)
        r = st("register", "--kind", "fix", "--what", "x", "--files", "core.py")
        check("a kind not in the list is refused", r.returncode != 0, r.stdout + r.stderr)
        st("start")
        answers()
        st("verify")
        r = st("start")
        check("start says the charter is unchanged instead of printing it again",
              "CHARTER.md: unchanged since the last ANCHOR" in r.stdout, r.stdout[:400])
        st("set", "routines", "on", "--words", "selfcheck"); st("set", "routine_at", "2", "--words", "selfcheck")
        one, two = '"%s" -c "print(1)"' % sys.executable, '"%s" -c "print(2)"' % sys.executable
        for _ in range(4):
            st("run", "--", one); st("run", "--", two)
        n = len([x for x in os.listdir(os.path.join(tmp, ".steward", "routines")) if x.endswith(".txt")])
        check("a pair saved as a routine is not saved again the other way round", n == 1, str(n))
        t2 = tempfile.mkdtemp(prefix="steward_selfcheck_cc_")
        os.makedirs(os.path.join(t2, ".claude")); os.makedirs(os.path.join(t2, ".steward"))
        shutil.copy(ME, os.path.join(t2, ".steward", "steward.py"))
        subprocess.run([sys.executable, os.path.join(t2, ".steward", "steward.py"), "init"], cwd=t2, capture_output=True, env=env)
        check("with Claude Code and no agent file, the rules block goes in CLAUDE.md",
              os.path.exists(os.path.join(t2, "CLAUDE.md")) and not os.path.exists(os.path.join(t2, "AGENTS.md")))
        shutil.rmtree(t2, ignore_errors=True)
        st("uninstall")
        check("uninstall removes the rules block", not os.path.exists(os.path.join(tmp, "AGENTS.md"))
              or MARK_A not in rd(os.path.join(tmp, "AGENTS.md")))
    except Exception as e:
        check("selfcheck ran to the end", False, repr(e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [x for x in results if not x[1]]
    for name, ok, detail in results:
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else "\n      " + detail.strip()[-300:].replace("\n", "\n      ")))
    print("\n%d of %d checks passed on Python %s." % (len(results) - len(bad), len(results), sys.version.split()[0]))
    sys.exit(1 if bad else 0)


def last_decision_in(folder):
    p = os.path.join(folder, ".steward", "record", "DECISIONS.md")
    hs = re.findall(r"^## (D\d+ .*)$", rd(p), re.M) if os.path.exists(p) else []
    return hs[-1] if hs else ""


# ============================================================================================== main
def main():
    if sys.version_info < (3, 8):
        sys.exit("Steward needs Python 3.8 or newer.")
    p = argparse.ArgumentParser(prog="steward.py", description="Keeps an AI on track in any project.")
    p.add_argument("--version", action="version", version="Steward " + VERSION)
    sub = p.add_subparsers(dest="cmd")
    pc = sub.add_parser("pieces"); pc.add_argument("--write")
    i = sub.add_parser("init"); i.add_argument("--protect", nargs="*", default=[]); i.add_argument("--test", default=None)
    i.add_argument("--words")
    sub.add_parser("settings")
    se = sub.add_parser("set"); se.add_argument("key"); se.add_argument("value"); se.add_argument("--words", required=True)
    for name in ("start", "verify", "map", "status", "pre", "post", "session", "uninstall", "selfcheck"):
        sub.add_parser(name)
    r = sub.add_parser("register")
    r.add_argument("--kind", required=True)
    r.add_argument("--what", required=True); r.add_argument("--files", default=""); r.add_argument("--owner-yes", dest="owner_yes")
    d = sub.add_parser("decide"); d.add_argument("text"); d.add_argument("--by", required=True)
    d.add_argument("--words", required=True); d.add_argument("--replaces")
    o = sub.add_parser("open"); o.add_argument("action", nargs="?", choices=["add", "done", "list"], default="list")
    o.add_argument("rest", nargs="*")
    fd = sub.add_parser("find"); fd.add_argument("name")
    ru = sub.add_parser("run"); ru.add_argument("command", nargs=argparse.REMAINDER)
    rt = sub.add_parser("routine"); rt.add_argument("name", nargs="?")
    tr = sub.add_parser("_runtests"); tr.add_argument("frozen"); tr.add_argument("out"); tr.add_argument("command_line")
    tr.add_argument("timeout")
    a = p.parse_args()
    if not a.cmd:
        print(__doc__)
        return
    table = {"pieces": cmd_pieces, "init": cmd_init, "settings": cmd_settings, "set": cmd_set, "start": cmd_start,
             "verify": cmd_verify, "register": cmd_register, "decide": cmd_decide, "open": cmd_open, "map": cmd_map,
             "find": cmd_find, "status": cmd_status, "run": cmd_run, "routine": cmd_routine, "pre": cmd_pre,
             "post": cmd_post, "session": cmd_session, "uninstall": cmd_uninstall, "selfcheck": cmd_selfcheck,
             "_runtests": cmd_runtests}
    if a.cmd in ("init", "set", "start", "verify", "register", "decide", "open", "map", "status", "post", "session",
                 "uninstall"):
        with Lock():
            table[a.cmd](a)
    else:
        table[a.cmd](a)


if __name__ == "__main__":
    main()
