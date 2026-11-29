#!/usr/bin/env python3
"""taskctl - task tracker for docs/10-production-readiness (build-first plan).

It tracks work. It never blocks it: no test run, no review and no dependency
stops a status change. Standard library only.

    taskctl next              # what to build next
    taskctl start P0-11       # mark IN_PROGRESS
    taskctl done  P0-11       # mark DONE (the code is written and wired)

Other commands: list, show, defer, block, board, audit.
`audit` only checks that the plan files are readable and linked (CI runs it).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "docs" / "10-production-readiness"
TASKS = PLAN / "tasks"
EVID = PLAN / "evidence"
STATUS_MD = PLAN / "STATUS.md"

STATUSES = ("TODO", "IN_PROGRESS", "BLOCKED", "DONE", "DEFERRED")
REQUIRED = ("id", "title", "priority", "phase", "source", "status", "depends_on")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def parse_front(text: str) -> dict[str, object]:
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise ValueError("no front matter")
    out: dict[str, object] = {}
    key: str | None = None
    for line in m.group(1).splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith("  - ") and key:
            cast = out[key]
            assert isinstance(cast, list)
            cast.append(line[4:].strip())
        elif ":" in line and not line.startswith(" "):
            key, val = (s.strip() for s in line.split(":", 1))
            if val == "":
                out[key] = []
            elif val.startswith("[") and val.endswith("]"):
                out[key] = [x.strip() for x in val[1:-1].split(",") if x.strip()]
            else:
                out[key] = val
        else:
            raise ValueError(f"bad front matter line: {line!r}")
    return out


class Task:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.text = path.read_text()
        self.meta = parse_front(self.text)

    def get(self, key: str) -> str:
        v = self.meta.get(key, "")
        return v if isinstance(v, str) else ""

    def lst(self, key: str) -> list[str]:
        v = self.meta.get(key, [])
        return v if isinstance(v, list) else []

    @property
    def id(self) -> str:
        return self.get("id")

    @property
    def status(self) -> str:
        return self.get("status")

    def set_status(self, status: str) -> None:
        assert status in STATUSES
        self.text = re.sub(r"(?m)^status: .*$", f"status: {status}", self.text, count=1)
        self.path.write_text(self.text)
        self.meta["status"] = status

    def missing_new_files(self) -> list[str]:
        """`NEW <path>` entries in `files:` that do not exist yet."""
        new = [f[4:].strip() for f in self.lst("files") if f.startswith("NEW ")]
        return [f for f in new if not any(c in f for c in "*?[") and not (ROOT / f).exists()]


def load_all() -> dict[str, Task]:
    tasks: dict[str, Task] = {}
    for p in sorted(TASKS.glob("*.md")):
        t = Task(p)
        tasks[t.id] = t
    return tasks


def get_task(tid: str) -> Task:
    tasks = load_all()
    if tid not in tasks:
        sys.exit(f"unknown task {tid}. Known: {', '.join(tasks)}")
    return tasks[tid]


def unmet_deps(tasks: dict[str, Task], t: Task) -> list[str]:
    return [d for d in t.lst("depends_on") if d in tasks and tasks[d].status != "DONE"]


# --------------------------------------------------------------- commands
def cmd_list(a: argparse.Namespace) -> int:
    for t in load_all().values():
        if a.status and t.status != a.status:
            continue
        if a.phase and t.get("phase") != a.phase:
            continue
        print(f"{t.id:8} {t.status:12} ph{t.get('phase')} {t.get('priority'):3} {t.get('title')}")
    return 0


def cmd_next(a: argparse.Namespace) -> int:
    """Open tasks, best first: in progress, then ready, then waiting on a dependency."""
    tasks = load_all()
    rows = []
    for t in tasks.values():
        if t.status not in ("TODO", "IN_PROGRESS") or (a.phase and t.get("phase") != a.phase):
            continue
        unmet = unmet_deps(tasks, t)
        rank = 0 if t.status == "IN_PROGRESS" else 1 if not unmet else 2
        rows.append((rank, t.get("phase"), t.get("priority"), t.id, t.get("title"), unmet))
    for rank, phase, prio, tid, title, unmet in sorted(rows)[: a.n]:
        note = "in progress" if rank == 0 else "ready" if rank == 1 else f"build first: {', '.join(unmet)}"
        print(f"{tid:8} ph{phase} {prio:3} {title}  [{note}]")
    if not rows:
        print("No open tasks.")
    return 0


def cmd_show(a: argparse.Namespace) -> int:
    print(get_task(a.id).path.read_text())
    return 0


def cmd_start(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    unmet = unmet_deps(load_all(), t)
    if unmet:
        print(f"NOTE: dependencies not DONE yet: {', '.join(unmet)}. You may continue.")
    t.set_status("IN_PROGRESS")
    refresh_board()
    print(f"{a.id} IN_PROGRESS.")
    return 0


def cmd_done(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    missing = t.missing_new_files()
    if missing:
        print(f"NOTE: planned new files not found: {', '.join(missing)}. Check nothing was forgotten.")
    unmet = unmet_deps(load_all(), t)
    if unmet:
        print(f"NOTE: dependencies not DONE yet: {', '.join(unmet)}.")
    t.set_status("DONE")
    refresh_board()
    print(f"{a.id} DONE (built; taskctl does not run tests).")
    return 0


def cmd_defer(a: argparse.Namespace) -> int:
    get_task(a.id).set_status("DEFERRED")
    refresh_board()
    print(f"{a.id} DEFERRED. {a.reason}".rstrip())
    return 0


def cmd_block(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    t.set_status("BLOCKED")
    with (PLAN / "BLOCKED.md").open("a") as fh:
        fh.write(f"- {now()} {a.id}: {a.reason}\n")
    refresh_board()
    print(f"{a.id} BLOCKED. Reason saved in BLOCKED.md. Move on to another task.")
    return 0


MARK_A, MARK_B = "<!-- BOARD:START -->", "<!-- BOARD:END -->"


def tested_mark(t: Task) -> str:
    """Only tasks finished under the earlier test-first flow have passing evidence."""
    if t.status != "DONE":
        return "-"
    p = EVID / f"{t.id}.evidence.json"
    ev = json.loads(p.read_text()) if p.exists() else {}
    return "yes" if ev.get("passed") and not ev.get("quick") else "no"


def refresh_board() -> str:
    tasks = load_all()
    counts = {s: sum(1 for t in tasks.values() if t.status == s) for s in STATUSES}
    rows = ["| ID | Pri | Ph | Status | Deps | Tested | Title |", "|---|---|---|---|---|---|---|"]
    for t in tasks.values():
        rows.append(f"| [{t.id}](tasks/{t.path.name}) | {t.get('priority')} | {t.get('phase')} | {t.status} | "
                    f"{', '.join(t.lst('depends_on')) or '-'} | {tested_mark(t)} | {t.get('title')} |")
    summary = (f"Total **{len(tasks)}** tasks. " + ", ".join(f"{s} {n}" for s, n in counts.items())
               + f". Generated {now()} by `scripts/taskctl.py board`. Do not edit by hand.")
    block = f"{MARK_A}\n{summary}\n\n" + "\n".join(rows) + f"\n{MARK_B}"
    text = STATUS_MD.read_text()
    new = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), lambda _m: block, text, flags=re.S)
    STATUS_MD.write_text(new)
    return summary


def cmd_board(_: argparse.Namespace) -> int:
    print(refresh_board())
    return 0


def cmd_audit(_: argparse.Namespace) -> int:
    tasks = load_all()
    bad: list[str] = []
    for t in tasks.values():
        missing = [k for k in REQUIRED if k not in t.meta]
        if missing:
            bad.append(f"{t.id}: missing front matter keys {missing}")
        if t.status not in STATUSES:
            bad.append(f"{t.id}: bad status {t.status}")
        for d in t.lst("depends_on"):
            if d not in tasks:
                bad.append(f"{t.id}: unknown dependency {d}")
    for md in PLAN.rglob("*.md"):
        for m in re.finditer(r"\]\((?!https?://|#|mailto:)([^)\s]+)\)", md.read_text()):
            target = m.group(1).split("#")[0]
            if target and not (md.parent / target).exists():
                bad.append(f"{md.relative_to(ROOT)}: broken link {target}")
    for b in bad:
        print("AUDIT FAIL", b)
    print(f"AUDIT {'FAILED' if bad else 'ok'}: {len(tasks)} tasks checked")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("--status")
    p.add_argument("--phase")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("next")
    p.add_argument("--phase")
    p.add_argument("-n", type=int, default=10)
    p.set_defaults(fn=cmd_next)
    for name, fn in (("show", cmd_show), ("start", cmd_start), ("done", cmd_done),
                     ("defer", cmd_defer), ("block", cmd_block)):
        p = sub.add_parser(name)
        p.add_argument("id")
        if name == "block":
            p.add_argument("reason")
        if name == "defer":
            p.add_argument("reason", nargs="?", default="")
        p.set_defaults(fn=fn)
    sub.add_parser("board").set_defaults(fn=cmd_board)
    sub.add_parser("audit").set_defaults(fn=cmd_audit)
    a = ap.parse_args()
    return int(a.fn(a))


if __name__ == "__main__":
    sys.exit(main())
