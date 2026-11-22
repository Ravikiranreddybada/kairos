# evidence/

Written by `scripts/taskctl.py`. Do not edit by hand. Do not delete.

| File | Written by | Meaning |
|---|---|---|
| `<ID>.state.json` | `taskctl start` | Base commit and start time |
| `<ID>.red.json` | `taskctl red` | The new tests failed BEFORE the change (proof they test something new) |
| `<ID>.evidence.json` | `taskctl verify` | Full run: commands, exit codes, output tails, guard warnings, `passed`, sha256 |

Commit these files with the task. A reviewer re-runs `taskctl verify` and compares. See [../06-verification-and-evidence.md](../06-verification-and-evidence.md).
