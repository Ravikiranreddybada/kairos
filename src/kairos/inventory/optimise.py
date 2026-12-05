"""Seeded sample-average two-echelon replenishment optimiser."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog


@dataclass(frozen=True)
class EchelonInput:
    stores: tuple[str, ...]
    demand_mean: tuple[float, ...]
    demand_sigma: tuple[float, ...]
    unit_cost: tuple[float, ...]
    capacity: float
    budget: float
    dc_unit_cost: float = 0.0
    holding_cost: float = 0.1
    stockout_cost: float = 2.0


def optimise(inp: EchelonInput, scenarios: int = 64, seed: int = 7) -> dict[str, object]:
    """LP SAA with nonnegative DC/store orders under capacity and budget."""
    n = len(inp.stores)
    rng = np.random.default_rng(seed)
    demand = np.maximum(rng.normal(inp.demand_mean, inp.demand_sigma, size=(scenarios, n)), 0)
    # Variables: dc, stores[n], shortage[scenario,n].  Shortages define expected lost-sales cost.
    total = 1 + n + scenarios * n
    c = np.zeros(total)
    c[0] = inp.dc_unit_cost + inp.holding_cost
    c[1 : 1 + n] = np.asarray(inp.unit_cost) + inp.holding_cost
    c[1 + n :] = inp.stockout_cost / scenarios
    A, b = [], []
    capacity = np.zeros(total)
    capacity[0] = 1
    capacity[1 : 1 + n] = 1
    A.append(capacity)
    b.append(inp.capacity)
    budget = np.zeros(total)
    budget[0] = inp.dc_unit_cost
    budget[1 : 1 + n] = inp.unit_cost
    A.append(budget)
    b.append(inp.budget)
    # Store inventory plus allocated DC stock must cover demand or pay shortage.
    for s in range(scenarios):
        for i in range(n):
            row = np.zeros(total)
            row[0] = -1
            row[1 + i] = -1
            row[1 + n + s * n + i] = -1
            A.append(row)
            b.append(-demand[s, i])
    solved = linprog(c, A_ub=np.asarray(A), b_ub=np.asarray(b), bounds=(0, None), method="highs")
    if not solved.success:
        raise ValueError(f"optimisation failed: {solved.message}")
    x = solved.x
    return {
        "method": "seeded_saa_linear_program",
        "seed": seed,
        "scenarios": scenarios,
        "dc_order_qty": round(float(x[0]), 2),
        "store_orders": {store: round(float(x[1 + i]), 2) for i, store in enumerate(inp.stores)},
        "capacity_used": round(float(x[: n + 1].sum()), 2),
        "budget_used": round(
            float(x[0] * inp.dc_unit_cost + x[1 : n + 1] @ np.asarray(inp.unit_cost)), 2
        ),
        "expected_shortage": round(float(x[1 + n :].sum() / scenarios), 2),
        "objective": round(float(solved.fun), 2),
    }
