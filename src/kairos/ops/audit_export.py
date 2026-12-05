"""Portable tamper-evident audit export signed with the configured export key."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime
from pathlib import Path
from typing import Any


def export_audit(ledger: Any, output: Path, start: str | None = None, end: str | None = None, key: str = "local-development-key") -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    records = ledger.find(limit=100_000)
    payload = {"generated_at": datetime.utcnow().isoformat() + "Z", "from": start, "to": end, "chain": ledger.verify_chain(), "records": records}
    data = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()
    digest = hashlib.sha256(data).hexdigest()
    manifest = {"sha256": digest, "records": len(records), "signature": hmac.new(key.encode(), digest.encode(), hashlib.sha256).hexdigest(), "algorithm": "HMAC-SHA256"}
    (output / "audit.json").write_bytes(data)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
