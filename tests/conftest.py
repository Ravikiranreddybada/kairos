from __future__ import annotations

import logging
import os

import pytest

from kairos.bootstrap import System, build, seed
from kairos.config import Settings
from kairos.data.synthetic import SyntheticDataset, generate
from kairos.forecasting.pipeline import TrainResult, train

logging.disable(logging.INFO)


# A real provider in .env must never reach the tests.
os.environ["KAIROS_LLM_PROVIDER"] = "fake"


@pytest.fixture(scope="session")
def dataset() -> SyntheticDataset:
    return generate(n_stores=2, n_skus=6, days=540, seed=11)


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return Settings(
        env="test",
        data_dir=tmp_path_factory.mktemp("kairos"),
        n_stores=2,
        n_skus=6,
        history_days=540,
        data_end="2026-09-30",
        seed=11,
        backtest_folds=2,
        api_keys=["test-key"],
        rate_limit_per_min=1000,
    )


@pytest.fixture(scope="session")
def trained(settings: Settings) -> tuple[System, TrainResult]:
    wh = seed(settings)
    result = train(wh, settings)
    return build(settings, wh=wh), result


@pytest.fixture(scope="session")
def system(trained: tuple[System, TrainResult]) -> System:
    return trained[0]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Keep external-service tests opt-in, including under unrelated -m filters."""
    import ast

    expression = config.option.markexpr

    def positively_requests_service(node: ast.AST, positive: bool = True) -> bool:
        if isinstance(node, ast.Name):
            return node.id == "service" and positive
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return positively_requests_service(node.operand, not positive)
        return any(
            positively_requests_service(child, positive) for child in ast.iter_child_nodes(node)
        )

    try:
        enabled = bool(expression) and positively_requests_service(
            ast.parse(expression, mode="eval")
        )
    except SyntaxError:
        enabled = False  # pytest reports invalid marker expressions itself.
    if enabled:
        return
    deselected = [item for item in items if item.get_closest_marker("service")]
    if deselected:
        items[:] = [item for item in items if not item.get_closest_marker("service")]
        config.hook.pytest_deselected(items=deselected)
