# Changelog

## 2.1 (December 2026)
Tested on a real research project (about 170 files, a 45-minute test suite). Fixed what that showed:
- **Background tests that time out are stopped completely.** Before, only the shell around the tests was stopped;
  the tests kept running in a deleted folder, wrote over the time-out note, and Steward reported "running" for ever,
  then started the whole suite again. Now the run gets its own process group, the whole group is stopped at the
  limit, the time it took is reported, and a stopped run is not started again until the code changes.
- **No test run on the first command.** Setup records where the code stands; tests run when it first changes.
- **`run --` keeps quoted parts.** One argument is run as written; several are quoted for the shell.
- **The rules block goes where the assistant reads it.** With Claude Code and no agent file, it goes in CLAUDE.md.

Improved:
- `find` counts names given a value (`x =`, `self.x =`) as defined, and lists code before notes and data.
- Your own kinds of change (`set kinds ...`), and kinds that need your yes wherever they happen
  (`set owner_yes_kinds ...`), for example a change to your design's foundations.
- The charter keeps your rules and Steward's starting suggestions apart, and setup asks whether to keep the
  suggestions.
- `start` prints your charter and words in full only after a long gap or when they changed, which saves usage.
- A routine isn't saved again the other way round; a changed answer label gets a clear message.
- `selfcheck`: 25 checks (was 16), passing on Python 3.8, 3.10, 3.11, 3.12 and 3.13.

## 2.0
First public version.
