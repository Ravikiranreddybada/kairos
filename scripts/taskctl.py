#!/usr/bin/env python3
"""taskctl - machine-checked task tracker for docs/10-production-readiness.

Why it exists: an AI agent can say "done" without doing the work. This tool
makes "done" a result of commands, not a claim. Standard library only.

Flow for one task:
    taskctl start  P0-01     # check dependencies, record the base commit
    (write the tests first)
    taskctl red    P0-01     # the new tests MUST fail now
    (write the code)
    taskctl verify P0-01     # anti-cheat guard + `make check` + task checks -> evidence JSON
    taskctl done   P0-01     # only works if evidence passed and code is unchanged since

Other commands: list, show, guard, block, board, audit [--rerun].
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "docs" / "10-production-readiness"
TASKS = PLAN / "tasks"
EVID = PLAN / "evidence"
STATUS_MD = PLAN / "STATUS.md"

GLOBAL_GATE = ["make check"]  # ruff + mypy + pytest + eval gate: exactly what CI runs
IGNORE_PREFIXES = ("web/", "docs/10-production-readiness/", ".venv/", "var/", "Claude outputs/")
SCAN_SKIP = ("scripts/taskctl.py",)
SCAN_SUFFIXES = (".py", ".yaml", ".yml", ".toml", ".sh", ".sql", ".ini", ".cfg", ".json", "Dockerfile")
PROTECTED = ("src/kairos/evals/thresholds.json",)
STATUSES = ("TODO", "IN_PROGRESS", "BLOCKED", "DONE")
REQUIRED = ("id", "title", "priority", "phase", "source", "status", "depends_on", "allowed", "tests", "verify")

FORBIDDEN = [  # (regex on an ADDED line, label)
    (r"#\s*type:\s*ignore", "new '# type: ignore'"),
    (r"NotImplementedError", "NotImplementedError left in code"),
    (r"\b(TODO|FIXME|XXX|HACK)\b", "TODO/FIXME marker"),
    (r"pytest\.mark\.(skip|skipif|xfail)|pytest\.(skip|xfail)\(", "skipped or xfail test"),
    (r"assert\s+True\b", "assert True"),
    (r"@unittest\.skip", "skipped test"),
]
WARN = [(r"^\s*pass\s*$", "bare 'pass' (is it a stub?)"), (r"#\s*noqa", "new '# noqa'")]


# ----------------------------------------------------------------- helpers
def sh(cmd: str, timeout: int = 1800) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired as e:
        return 124, f"TIMEOUT after {timeout}s\n{e.stdout or ''}"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout


def head_sha() -> str:
    return git("rev-parse", "HEAD").strip()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def tail(text: str, n: int = 40) -> str:
    return "\n".join(text.strip().splitlines()[-n:])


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

    def allowed(self) -> tuple[list[str], list[str]]:
        """(patterns the task may touch, NEW files that must exist after)."""
        pats, new = [], []
        for a in self.lst("allowed"):
            if a.startswith("NEW "):
                new.append(a[4:].strip())
                pats.append(a[4:].strip())
            else:
                pats.append(a)
        return pats, new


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


def state_path(tid: str, kind: str = "state") -> Path:
    return EVID / f"{tid}.{kind}.json"


def read_json(p: Path) -> dict[str, object] | None:
    return json.loads(p.read_text()) if p.exists() else None


# ------------------------------------------------------------ change set
def git_z(*args: str) -> list[str]:
    """NUL-separated git output: safe for paths that contain spaces."""
    return [x for x in git(*args, "-z").split("\0") if x]


def changed_files(base: str) -> list[str]:
    tracked = git_z("diff", "--name-only", base)
    untracked = git_z("ls-files", "--others", "--exclude-standard")
    return sorted({f for f in [*tracked, *untracked] if not f.startswith(IGNORE_PREFIXES)})


def added_lines(base: str, files: list[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    untracked = set(git_z("ls-files", "--others", "--exclude-standard"))
    cur = ""
    for line in git("diff", "-U0", base).splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:]
        elif line.startswith("+") and not line.startswith("+++") and cur in files:
            out.append((cur, line[1:]))
    for f in files:
        if f in untracked and (ROOT / f).is_file():
            with contextlib.suppress(UnicodeDecodeError):  # binary files are not scanned
                out.extend((f, ln) for ln in (ROOT / f).read_text().splitlines())
    return out


def fingerprint(base: str) -> str:
    files = changed_files(base)
    h = hashlib.sha256()
    h.update(git("diff", "--binary", base, "--", *files).encode() if files else b"")
    for f in files:
        p = ROOT / f
        if p.is_file():
            h.update(f.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def run_guard(t: Task, base: str) -> tuple[list[str], list[str]]:
    fails: list[str] = []
    warns: list[str] = []
    files = changed_files(base)
    pats, new = t.allowed()
    if not files:
        fails.append("no changes found against the base commit: nothing was built")
    for f in files:
        if not any(fnmatch.fnmatch(f, p) for p in pats):
            fails.append(f"out of scope: {f} is not in this task's allowed list")
        if f in PROTECTED:
            fails.append(f"protected file changed: {f} (never edit eval thresholds)")
    for f in new:
        p = ROOT / f
        n = len([x for x in p.read_text().splitlines() if x.strip()]) if p.is_file() else 0
        need = 0 if f.endswith("__init__.py") and p.is_file() else 5  # empty __init__.py files are normal
        if p.is_file() and n >= need:
            continue
        fails.append(f"NEW file missing or near-empty: {f} ({n} non-blank lines)")
    deleted = git_z("diff", "--diff-filter=D", "--name-only", base, "--", "tests")
    fails += [f"test file deleted: {d}" for d in deleted]
    removed = added = 0
    for line in git("diff", "-U0", base, "--", "tests").splitlines():
        if re.match(r"^-\s*assert\b", line):
            removed += 1
        elif re.match(r"^\+\s*assert\b", line):
            added += 1
    if removed > added:
        fails.append(f"tests weakened: {removed} assert lines removed, only {added} added")
    for f, line in added_lines(base, files):
        if f in SCAN_SKIP or not (f.endswith(SCAN_SUFFIXES) or f.endswith("Dockerfile")):
            continue
        for rx, label in FORBIDDEN:
            if re.search(rx, line):
                fails.append(f"{label}: {f}: {line.strip()[:100]}")
        for rx, label in WARN:
            if re.search(rx, line):
                warns.append(f"{label}: {f}: {line.strip()[:100]}")
    fails += frontmatter_tamper(base)
    return fails, warns


def frontmatter_tamper(base: str) -> list[str]:
    """An agent must not edit a task's own checks (allowed/tests/verify/depends_on). Only `status` may change."""
    out: list[str] = []
    for p in sorted(TASKS.glob("*.md")):
        rel = p.relative_to(ROOT).as_posix()
        old = git("show", f"{base}:{rel}")
        if not old:
            continue  # task file is new since the base: nothing to compare
        before, after = parse_front(old), parse_front(p.read_text())
        before.pop("status", None)
        after.pop("status", None)
        if before != after:
            keys = sorted(k for k in {*before, *after} if before.get(k) != after.get(k))
            out.append(f"task checks edited: {rel} changed front matter keys {keys}")
    return out


# --------------------------------------------------------------- commands
def cmd_list(a: argparse.Namespace) -> int:
    for t in load_all().values():
        if a.status and t.status != a.status:
            continue
        if a.phase and t.get("phase") != a.phase:
            continue
        print(f"{t.id:8} {t.status:12} ph{t.get('phase')} {t.get('priority'):3} {t.get('title')}")
    return 0


def cmd_show(a: argparse.Namespace) -> int:
    print(get_task(a.id).path.read_text())
    return 0


def cmd_start(a: argparse.Namespace) -> int:
    tasks = load_all()
    t = get_task(a.id)
    unmet = [d for d in t.lst("depends_on") if tasks[d].status != "DONE"]
    if unmet:
        print(f"BLOCKED: dependencies not DONE: {', '.join(unmet)}")
        return 1
    base = a.base or head_sha()
    dirty = changed_files(base)
    if dirty and not a.base:
        print("REFUSED: the working tree has changes. Commit or stash them first (Step 0), so the guard sees only this task:")
        print("  " + "\n  ".join(dirty[:20]))
        return 1
    EVID.mkdir(parents=True, exist_ok=True)
    state_path(a.id).write_text(json.dumps({"id": a.id, "base": base, "started_at": now()}, indent=2))
    t.set_status("IN_PROGRESS")
    print(f"{a.id} IN_PROGRESS. base={base[:10]}. Next: write tests, then `taskctl red {a.id}`.")
    return 0


def base_of(tid: str) -> str:
    st = read_json(state_path(tid))
    if not st:
        sys.exit(f"run `taskctl start {tid}` first")
    return str(st["base"])


def cmd_red(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    base_of(a.id)
    results, all_fail = [], True
    for cmd in t.lst("tests"):
        code, out = sh(cmd)
        results.append({"cmd": cmd, "exit": code, "tail": tail(out, 15)})
        print(f"[{'FAIL (good)' if code else 'PASS (bad)'}] {cmd}")
        all_fail &= code != 0
    state_path(a.id, "red").write_text(json.dumps(
        {"id": a.id, "at": now(), "results": results, "all_failed_before_change": all_fail}, indent=2))
    if not all_fail:
        print("RED CHECK FAILED: some task tests already pass. They prove nothing. Make them test new behaviour.")
        return 1
    print("Red check ok: the new tests fail before the change. Now write the code.")
    return 0


def cmd_guard(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    fails, warns = run_guard(t, a.base or base_of(a.id))
    for w in warns:
        print("WARN ", w)
    for f in fails:
        print("FAIL ", f)
    print("GUARD", "FAILED" if fails else "ok")
    return 1 if fails else 0


def precheck_state() -> str:
    """`make check` runs the eval gate on var/ (it does not seed). Fail early with a clear message."""
    data = ROOT / os.environ.get("KAIROS_DATA_DIR", "var")
    if not (data / "warehouse.duckdb").exists() or not (data / "registry").exists():
        return f"PRECHECK FAILED: {data} has no warehouse or champion model. Run `make seed train`, then verify again."
    return ""


def cmd_verify(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    base = base_of(a.id)
    red = read_json(state_path(a.id, "red"))
    problems: list[str] = []
    if not red or not red.get("all_failed_before_change"):
        problems.append("no valid red evidence: run `taskctl red` BEFORE writing code")
    fails, warns = run_guard(t, base)
    problems += [f"guard: {f}" for f in fails]
    if not a.quick:
        pre = precheck_state()
        if pre:
            print(pre)
            return 1
    cmds = ([] if a.quick else GLOBAL_GATE) + t.lst("verify")
    results = []
    for cmd in cmds:
        code, out = sh(cmd)
        results.append({"cmd": cmd, "exit": code, "tail": tail(out, 25)})
        print(f"[{'ok' if code == 0 else 'FAIL'}] {cmd}")
        if code != 0:
            problems.append(f"command failed (exit {code}): {cmd}")
    ev: dict[str, object] = {
        "id": a.id, "at": now(), "base": base, "head": head_sha(), "fingerprint": fingerprint(base),
        "quick": a.quick, "changed_files": changed_files(base), "guard_warnings": warns,
        "commands": results, "problems": problems, "passed": not problems}
    ev["sha256"] = hashlib.sha256(json.dumps(ev, sort_keys=True).encode()).hexdigest()
    EVID.mkdir(parents=True, exist_ok=True)
    state_path(a.id, "evidence").write_text(json.dumps(ev, indent=2))
    for w in warns:
        print("WARN ", w)
    for p in problems:
        print("PROBLEM", p)
    print(f"VERIFY {'PASSED' if not problems else 'FAILED'} -> {state_path(a.id, 'evidence').relative_to(ROOT)}")
    if a.quick:
        print("(--quick evidence can never mark a task DONE)")
    return 0 if not problems else 1


def cmd_done(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    ev = read_json(state_path(a.id, "evidence"))
    if not ev or not ev.get("passed") or ev.get("quick"):
        print("REFUSED: no passing full evidence. Run `taskctl verify` (without --quick).")
        return 1
    if ev["fingerprint"] != fingerprint(str(ev["base"])):
        print("REFUSED: code changed after verify. Run `taskctl verify` again.")
        return 1
    t.set_status("DONE")
    print(f"{a.id} DONE. Evidence sha256 {str(ev['sha256'])[:12]}. Run `taskctl board`.")
    return 0


def cmd_block(a: argparse.Namespace) -> int:
    t = get_task(a.id)
    t.set_status("BLOCKED")
    with (PLAN / "BLOCKED.md").open("a") as fh:
        fh.write(f"- {now()} {a.id}: {a.reason}\n")
    print(f"{a.id} BLOCKED. Reason saved in BLOCKED.md. Never write 'mostly done'.")
    return 0


MARK_A, MARK_B = "<!-- BOARD:START -->", "<!-- BOARD:END -->"


def cmd_board(_: argparse.Namespace) -> int:
    tasks = load_all()
    counts = {s: sum(1 for t in tasks.values() if t.status == s) for s in STATUSES}
    rows = ["| ID | Pri | Ph | Status | Deps | Evidence | Title |", "|---|---|---|---|---|---|---|"]
    for t in tasks.values():
        ev = read_json(state_path(t.id, "evidence"))
        mark = f"`{str(ev['sha256'])[:10]}` {'pass' if ev.get('passed') else 'FAIL'}" if ev else "-"
        rows.append(f"| [{t.id}](tasks/{t.path.name}) | {t.get('priority')} | {t.get('phase')} | {t.status} | "
                    f"{', '.join(t.lst('depends_on')) or '-'} | {mark} | {t.get('title')} |")
    summary = (f"Total **{len(tasks)}** tasks. " + ", ".join(f"{s} {n}" for s, n in counts.items())
               + f". Generated {now()} by `scripts/taskctl.py board`. Do not edit by hand.")
    block = f"{MARK_A}\n{summary}\n\n" + "\n".join(rows) + f"\n{MARK_B}"
    text = STATUS_MD.read_text()
    new = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), lambda _m: block, text, flags=re.S)
    STATUS_MD.write_text(new)
    print(summary)
    return 0


def ancestors(tasks: dict[str, Task], tid: str) -> set[str]:
    seen: set[str] = set()
    stack = list(tasks[tid].lst("depends_on"))
    while stack:
        d = stack.pop()
        if d in tasks and d not in seen:
            seen.add(d)
            stack.extend(tasks[d].lst("depends_on"))
    return seen


def cmd_audit(a: argparse.Namespace) -> int:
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
        made_by_ancestors = {a[4:].strip() for anc in ancestors(tasks, t.id) for a in tasks[anc].lst("allowed")
                             if a.startswith("NEW ")}
        for p in t.lst("allowed"):
            if p.startswith("NEW ") or any(c in p for c in "*?["):
                continue
            if not (ROOT / p).exists() and p not in made_by_ancestors:
                bad.append(f"{t.id}: allowed path does not exist and no earlier task creates it: {p}")
        if t.status == "DONE":
            ev = read_json(state_path(t.id, "evidence"))
            red = read_json(state_path(t.id, "red"))
            if not ev or not ev.get("passed") or ev.get("quick"):
                bad.append(f"{t.id}: DONE without passing evidence (false claim)")
            if not red or not red.get("all_failed_before_change"):
                bad.append(f"{t.id}: DONE without red evidence")
            for d in t.lst("depends_on"):
                if tasks[d].status != "DONE":
                    bad.append(f"{t.id}: DONE but dependency {d} is {tasks[d].status}")
            if a.rerun and ev:
                for cmd in t.lst("verify"):
                    code, _ = sh(cmd)
                    print(f"[rerun {'ok' if code == 0 else 'FAIL'}] {t.id}: {cmd}")
                    if code != 0:
                        bad.append(f"{t.id}: rerun failed: {cmd}")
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
    for name, fn in (("show", cmd_show), ("start", cmd_start), ("red", cmd_red), ("guard", cmd_guard),
                     ("verify", cmd_verify), ("done", cmd_done), ("block", cmd_block)):
        p = sub.add_parser(name)
        p.add_argument("id")
        if name == "block":
            p.add_argument("reason")
        if name in ("start", "guard"):
            p.add_argument("--base")
        if name == "verify":
            p.add_argument("--quick", action="store_true", help="skip `make check` (cannot mark DONE)")
        p.set_defaults(fn=fn)
    sub.add_parser("board").set_defaults(fn=cmd_board)
    p = sub.add_parser("audit")
    p.add_argument("--rerun", action="store_true", help="re-run verify commands of DONE tasks")
    p.set_defaults(fn=cmd_audit)
    a = ap.parse_args()
    return int(a.fn(a))


if __name__ == "__main__":
    sys.exit(main())
