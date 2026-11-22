from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from kairos.bootstrap import System, build, seed
from kairos.config import Settings
from kairos.data.synthetic import SyntheticDataset, generate
from kairos.forecasting.pipeline import TrainResult, train
from kairos.llm.client import FakeLLM

logging.disable(logging.INFO)


@pytest.fixture(scope="session")
def dataset() -> SyntheticDataset:
    return generate(n_stores=2, n_skus=6, days=540, seed=11)


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return Settings(env="test", data_dir=tmp_path_factory.mktemp("kairos"), n_stores=2, n_skus=6,
                    history_days=540, seed=11, backtest_folds=2, api_keys=["test-key"], rate_limit_per_min=1000)


@pytest.fixture(scope="session")
def trained(settings: Settings) -> tuple[System, TrainResult]:
    wh = seed(settings)
    result = train(wh, settings)
    return build(settings, wh=wh), result


@pytest.fixture(scope="session")
def system(trained: tuple[System, TrainResult]) -> System:
    return trained[0]


@pytest.fixture()
def http_client(system: System, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    from kairos.api.main import app

    monkeypatch.setenv("KAIROS_ENV", "test")
    assert system.settings.env == "test"
    assert isinstance(system.copilot.llm, FakeLLM)
    app.state.system = system
    with TestClient(app) as client:
        yield client


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Deselect (never skip) `service` tests unless the -m expression names `service`."""
    if "service" in (config.option.markexpr or ""):
        return
    keep = [i for i in items if "service" not in i.keywords]
    gone = [i for i in items if "service" in i.keywords]
    if gone:
        config.hook.pytest_deselected(items=gone)
        items[:] = keep
