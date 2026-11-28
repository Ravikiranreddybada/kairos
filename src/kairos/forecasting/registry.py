"""File-based model registry with champion/challenger promotion gates.

Layout::

    registry/
      champion.json                 -> {"run_id": ..., "promoted_at": ...}
      runs/<run_id>/
        manifest.json               -> spec, metrics, gates, data fingerprint, versions
        lightgbm.txt                -> booster (if used)
        calibrator.json             -> conformal quantiles + scales
        quality.json                -> data contract report for the training set

Every forecast row carries ``run_id``, so any number shown to a planner can be
traced to the exact data, code version and metrics that produced it.

The interface (``save_run`` / ``load_manifest`` / ``champion``) is the seam for
MLflow or SageMaker Model Registry (ADR-0008). If ``mlflow`` is installed and
``MLFLOW_TRACKING_URI`` is set, runs are mirrored there too.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from kairos.observability import get_logger

log = get_logger(__name__)


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str


@runtime_checkable
class ArtifactStore(Protocol):
    def put(self, key: str, content: bytes, *, immutable: bool = False) -> None: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def list(self, prefix: str) -> list[str]: ...


class LocalArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        (self.root / "runs").mkdir(parents=True, exist_ok=True)

    def put(self, key: str, content: bytes, *, immutable: bool = False) -> None:
        path = self.root / key
        if immutable and path.exists():
            raise FileExistsError(f"immutable artifact already exists: {key}")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(path)

    def get(self, key: str) -> bytes:
        return (self.root / key).read_bytes()

    def exists(self, key: str) -> bool:
        return (self.root / key).exists()

    def list(self, prefix: str) -> list[str]:
        base = self.root / prefix
        if not base.exists():
            return []
        return sorted(
            str(path.relative_to(self.root)) for path in base.rglob("*") if path.is_file()
        )


class Registry:
    def __init__(self, store: ArtifactStore | Path) -> None:
        self.store = LocalArtifactStore(store) if isinstance(store, Path) else store
        self.root = self.store.root if isinstance(self.store, LocalArtifactStore) else None

    def run_dir(self, run_id: str) -> Path:
        if self.root is None:
            raise RuntimeError("run_dir is only available for the local artifact store")
        return self.root / "runs" / run_id

    def new_run_id(self) -> str:
        return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    def save_run(
        self, run_id: str, manifest: dict[str, Any], files: dict[str, str | bytes]
    ) -> Path:
        prefix = f"runs/{run_id}"
        if self.store.exists(f"{prefix}/manifest.json"):
            raise FileExistsError(f"immutable run already exists: {run_id}")
        manifest = {
            **manifest,
            "run_id": run_id,
            "created_at": datetime.now(UTC).isoformat(),
            "python": platform.python_version(),
        }
        payloads = {
            "manifest.json": json.dumps(manifest, indent=2, default=str).encode(),
            **{
                name: content if isinstance(content, bytes) else content.encode()
                for name, content in files.items()
            },
        }
        if isinstance(self.store, LocalArtifactStore):
            d = self.run_dir(run_id)
            tmp = d.with_suffix(".tmp")
            if tmp.exists():
                shutil.rmtree(tmp)
            tmp.mkdir(parents=True)
            for name, content in payloads.items():
                path = tmp / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            tmp.rename(d)
        else:
            for name, content in payloads.items():
                self.store.put(f"{prefix}/{name}", content, immutable=True)
        self._mirror_mlflow(manifest)
        return Path(prefix)

    def load_manifest(self, run_id: str) -> dict[str, Any]:
        return json.loads(self.read_file(run_id, "manifest.json"))

    def read_file(self, run_id: str, name: str) -> str:
        return self.store.get(f"runs/{run_id}/{name}").decode()

    def champion(self) -> str | None:
        return (
            json.loads(self.store.get("champion.json"))["run_id"]
            if self.store.exists("champion.json")
            else None
        )

    def promote(self, run_id: str, reason: str) -> None:
        history = (
            json.loads(self.store.get("champion.json")).get("history", [])
            if self.store.exists("champion.json")
            else []
        )
        prev = self.champion()
        if prev:
            history.append({"run_id": prev, "replaced_at": datetime.now(UTC).isoformat()})
        data = {
            "run_id": run_id,
            "promoted_at": datetime.now(UTC).isoformat(),
            "reason": reason,
            "history": history[-20:],
        }
        self.store.put("champion.json", json.dumps(data, indent=2).encode())
        log.info("promoted run", fields={"run_id": run_id, "previous": prev, "reason": reason})

    def rollback(self) -> str:
        data = json.loads(self.store.get("champion.json"))
        if not data.get("history"):
            raise RuntimeError("no previous champion to roll back to")
        prev = data["history"].pop()["run_id"]
        data.update(run_id=prev, promoted_at=datetime.now(UTC).isoformat(), reason="rollback")
        self.store.put("champion.json", json.dumps(data, indent=2).encode())
        return prev

    def list_runs(self) -> list[str]:
        keys = self.store.list("runs")
        return sorted({key.split("/")[1] for key in keys if key.count("/") >= 2})

    @staticmethod
    def _mirror_mlflow(manifest: dict[str, Any]) -> None:
        if not os.environ.get("MLFLOW_TRACKING_URI"):
            return
        try:
            import mlflow
        except ImportError:
            return
        with mlflow.start_run(run_name=manifest["run_id"]):
            mlflow.log_params({k: str(v) for k, v in manifest.get("spec", {}).items()})
            flat = {
                k: v for k, v in manifest.get("metrics", {}).items() if isinstance(v, int | float)
            }
            mlflow.log_metrics(flat)


def evaluate_gates(
    challenger: dict[str, float],
    champion: dict[str, float] | None,
    quality_passed: bool,
    nominal_coverage: float,
    min_improvement: float,
    dm_p_value: float | None = None,
    dm_alpha: float = 0.10,
    champion_unservable: str | None = None,
) -> list[GateResult]:
    """Promotion policy. All gates must pass.

    Champion and challenger are scored on the *same* backtest folds, so the
    comparison is apples-to-apples even though the champion was trained earlier.
    With a champion, the gain must also be statistically significant
    (one-sided Diebold-Mariano p-value < ``dm_alpha``), so we do not promote noise.
    """
    gates = [GateResult("data_quality", quality_passed, "training data passed contracts")]
    cov = challenger["coverage_empirical"]
    gates.append(
        GateResult(
            "interval_calibration",
            nominal_coverage - 0.05 <= cov <= nominal_coverage + 0.10,
            f"empirical {cov:.3f} vs nominal {nominal_coverage:.2f}",
        )
    )
    gates.append(
        GateResult("beats_naive", challenger["mase"] < 1.0, f"MASE {challenger['mase']:.3f} < 1")
    )
    gates.append(
        GateResult(
            "bias", abs(challenger["bias"]) < 0.1, f"|bias| {abs(challenger['bias']):.3f} < 0.10"
        )
    )
    if champion_unservable:
        gates.append(
            GateResult("beats_champion", True, f"champion unservable: {champion_unservable}")
        )
    elif champion is None:
        gates.append(GateResult("beats_champion", True, "no champion yet"))
    else:
        target = champion["wape"] * (1 - min_improvement)
        gates.append(
            GateResult(
                "beats_champion",
                challenger["wape"] <= target,
                f"WAPE {challenger['wape']:.4f} <= {target:.4f} (champion {champion['wape']:.4f})",
            )
        )
        p = 1.0 if dm_p_value is None else dm_p_value
        gates.append(
            GateResult(
                "significant_improvement",
                p < dm_alpha,
                f"Diebold-Mariano one-sided p {p:.4f} < {dm_alpha}",
            )
        )
    return gates
