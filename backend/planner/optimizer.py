"""Crop portfolio optimization with linear programming.

Let x_i be hectares of crop i. With price p_i (NPR/kg), yield y_i (kg/ha),
cost c_i (NPR/ha), water w_i (m³/ha) and labour l_i (person-days/ha):

    maximize   Z = Σ (p_i·y_i − c_i)·x_i
    subject to Σ x_i       ≤ A   (land, ha)
               Σ c_i·x_i   ≤ B   (budget, NPR)
               Σ w_i·x_i   ≤ W   (water, m³)
               Σ l_i·x_i   ≤ L   (labour, person-days)
               Σ x_i (crops needing irrigation) ≤ I   (irrigated land, ha)
               L_i ≤ x_i ≤ U_i   (U_i = 0 for unsuitable crops)

SciPy's linprog (HiGHS) minimizes, so we minimize −Z. The result is checked
against every limit before it is returned.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog

TOL = 1e-6


@dataclass
class CropInput:
    key: str  # any identifier, e.g. crop id
    name: str
    price: float  # NPR/kg
    yield_kg: float  # kg/ha
    cost: float  # NPR/ha
    water: float  # m³/ha
    labour: float  # person-days/ha
    min_area: float = 0.0  # ha
    max_area: float | None = None  # ha; None = no crop-specific cap
    suitable: bool = True
    needs_irrigation: bool = False

    @property
    def net_per_ha(self) -> float:
        return self.price * self.yield_kg - self.cost


@dataclass
class Limits:
    land: float
    budget: float
    water: float | None = None  # None = not limiting
    labour: float | None = None
    max_share: float = 1.0  # max fraction of land for any one crop (risk spreading)
    irrigated_land: float | None = None  # ha; None = not limiting


@dataclass
class Allocation:
    key: str
    name: str
    area: float
    revenue: float
    cost: float
    profit: float
    water: float
    labour: float
    break_even_price: float | None


@dataclass
class Result:
    status: str  # optimal | infeasible | error
    message: str
    allocations: list[Allocation] = field(default_factory=list)
    revenue: float = 0.0
    cost: float = 0.0
    profit: float = 0.0
    usage: dict = field(default_factory=dict)  # resource -> {used, limit, slack, binding, shadow_price}
    checks_passed: bool = False


def optimize(crops: list[CropInput], limits: Limits) -> Result:
    if not crops:
        return Result("infeasible", "No crops to plan.")
    if limits.land <= 0:
        return Result("infeasible", "Land must be more than zero.")
    if limits.budget < 0:
        return Result("infeasible", "Budget cannot be negative.")
    if not 0 < limits.max_share <= 1:
        return Result("infeasible", "Maximum share per crop must be between 0 and 100%.")

    n = len(crops)
    c = -np.array([cr.net_per_ha for cr in crops])

    rows, rhs, names = [], [], []
    rows.append(np.ones(n)); rhs.append(limits.land); names.append("land")
    rows.append(np.array([cr.cost for cr in crops])); rhs.append(limits.budget); names.append("budget")
    if limits.water is not None:
        rows.append(np.array([cr.water for cr in crops])); rhs.append(limits.water); names.append("water")
    if limits.labour is not None:
        rows.append(np.array([cr.labour for cr in crops])); rhs.append(limits.labour); names.append("labour")
    if limits.irrigated_land is not None:
        rows.append(np.array([1.0 if cr.needs_irrigation else 0.0 for cr in crops]))
        rhs.append(limits.irrigated_land); names.append("irrigated_land")
    A_ub, b_ub = np.vstack(rows), np.array(rhs, dtype=float)

    share_cap = limits.max_share * limits.land
    bounds = []
    for cr in crops:
        if not cr.suitable:
            if cr.min_area > 0:
                return Result("infeasible", f"{cr.name} is not suitable here, so it cannot have a minimum area.")
            bounds.append((0.0, 0.0))
            continue
        upper = share_cap if cr.max_area is None else min(cr.max_area, share_cap)
        if cr.min_area > upper + TOL:
            return Result("infeasible", f"{cr.name}: minimum area is larger than the allowed maximum.")
        bounds.append((cr.min_area, upper))

    try:
        res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
    except Exception as exc:  # pragma: no cover - defensive
        return Result("error", f"Solver error: {exc}")

    if res.status == 2:
        return Result("infeasible", "No plan fits these limits. Lower the minimum areas or raise budget, water or labour.")
    if res.status != 0:
        return Result("error", f"Solver stopped: {res.message}")

    x = np.where(np.abs(res.x) < TOL, 0.0, res.x)
    allocations = []
    for cr, area in zip(crops, x):
        revenue = cr.price * cr.yield_kg * area
        cost = cr.cost * area
        allocations.append(
            Allocation(
                key=cr.key, name=cr.name, area=float(area), revenue=float(revenue), cost=float(cost),
                profit=float(revenue - cost), water=float(cr.water * area), labour=float(cr.labour * area),
                break_even_price=(cr.cost / cr.yield_kg) if cr.yield_kg > 0 else None,
            )
        )

    used = A_ub @ x
    marginals = getattr(getattr(res, "ineqlin", None), "marginals", None)
    usage = {}
    for i, name in enumerate(names):
        slack = float(b_ub[i] - used[i])
        usage[name] = {
            "used": float(used[i]),
            "limit": float(b_ub[i]),
            "slack": slack,
            "binding": bool(slack <= max(TOL, 1e-7 * abs(b_ub[i]))),
            # Extra profit (NPR) from one more unit of this resource; 0 if not limiting.
            "shadow_price": float(-marginals[i]) if marginals is not None else None,
        }

    checks_passed = bool(all(u["used"] <= u["limit"] * (1 + 1e-9) + TOL for u in usage.values()) and all(
        lo - TOL <= xi <= hi + TOL for xi, (lo, hi) in zip(x, bounds)
    ))
    if not checks_passed:  # pragma: no cover - should never happen with HiGHS
        return Result("error", "The solver result broke a resource limit, so it was rejected.")

    revenue = sum(a.revenue for a in allocations)
    cost = sum(a.cost for a in allocations)
    msg = "Optimal plan found."
    if revenue - cost <= TOL:
        msg = "No crop is expected to make a profit with these assumptions, so the best plan is to plant nothing."
    return Result(
        "optimal", msg, allocations, revenue=float(revenue), cost=float(cost),
        profit=float(revenue - cost), usage=usage, checks_passed=True,
    )
