# BLOCKED tasks

`taskctl block <ID> "reason"` appends a line here. A blocked task needs a human or a dependency fix. Do not mark it done.
Remove a line only when the reason is fixed and the task is restarted with `taskctl start`.

Entries (newest last):
- 2026-11-22T05:24:42+00:00 P1-04: Required otel extra changes pyproject.toml, but uv.lock is outside the allowed list; leaving the E-09 lock stale would fail CI
- 2026-11-22T05:26:16+00:00 P2-10: Required Presidio extra changes pyproject.toml, but uv.lock is outside the allowed list; leaving the E-09 lock stale would fail CI
