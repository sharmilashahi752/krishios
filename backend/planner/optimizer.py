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

Financial risk (Rockafellar and Uryasev's CVaR, still a linear programme):
S simulated seasons give the profit per hectare of each crop in season s,
P_s,i (random market-wide and crop-specific price shocks, yield shocks and a
cost shock, as in Krishi Finance). CVaR_10 is the average profit of the worst
10% of seasons. With extra variables η and u_s ≥ 0:

    CVaR_10 = max  η − 1/(0.1·S) · Σ u_s    with  u_s ≥ η − Σ_i P_s,i·x_i

    risk = "profit"   maximize Z (expected profit only)
    risk = "balanced" maximize ½·Z + ½·CVaR_10
    risk = "safe"     maximize CVaR_10 (best result in a bad season)

When prices move so much that every mix loses in a bad season, "safe" alone would plant
nothing. It then takes the smallest weight on Z (SAFE_STEPS) with which a mix is worth
planting: the one that loses least in a bad season for what it earns, still more careful
than "balanced". The message says so.

Spreading land over crops whose prices do not move together raises CVaR, so
the safer plans mix more crops. The size of the price shocks is measured from years of
Kalimati prices where there are enough (crops/swings.py); the rest is an assumption.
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
    price_vol: float | None = None  # how much its price moves; None = the assumed size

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
    risk: dict = field(default_factory=dict)  # risk goal and simulated profit spread of this plan


RISK_WEIGHT = {"profit": 1.0, "balanced": 0.5, "safe": 0.0}  # weight on expected profit; the rest on CVaR
SAFE_STEPS = (0.1, 0.2, 0.3, 0.4)  # tried in turn when "safe" would plant nothing
TAIL = 0.10  # "bad season" = worst 10% of simulated seasons
VOL = {"price": 0.20, "yield": 0.15, "cost": 0.08}  # same defaults as Krishi Finance


def price_shocks(rng, sizes, runs: int, change: float = 0.0) -> np.ndarray:
    """runs × crops matrix that prices are multiplied with. Half of the risk is shared by all crops."""
    half = np.sqrt(0.5) * np.asarray(sizes, dtype=float)
    market = rng.normal(0, 1, size=(runs, 1)) * half
    own = rng.normal(0, 1, size=(runs, len(half))) * half
    return np.clip(1 + change + market + own, 0.05, None)


def simulated_profit_per_ha(crops: list[CropInput], runs: int, seed: int) -> np.ndarray:
    """runs × crops matrix of profit per hectare in simulated seasons.
    Half of the price risk is shared by all crops (the market), half is crop-specific."""
    rng = np.random.default_rng(seed)
    n = len(crops)
    rev = np.array([cr.price * cr.yield_kg for cr in crops])
    cost = np.array([cr.cost for cr in crops])
    p = price_shocks(rng, [cr.price_vol or VOL["price"] for cr in crops], runs)
    y = np.clip(1 + rng.normal(0, VOL["yield"], size=(runs, n)), 0.0, None)
    c = np.clip(1 + rng.normal(0, VOL["cost"], size=(runs, 1)), 0.3, None)
    return rev * p * y - cost * c


def risk_summary(crops: list[CropInput], x, runs: int = 4000, seed: int = 7) -> dict:
    """Profit spread of a plan on fresh simulated seasons (not the ones it was optimized on)."""
    profit = simulated_profit_per_ha(crops, runs, seed) @ np.asarray(x, dtype=float)
    tail = np.sort(profit)[: max(1, int(TAIL * runs))]
    return {
        "expected_profit": float(profit.mean()),
        "bad_season_profit": float(tail.mean()),  # average of the worst 10%
        "p10": float(np.percentile(profit, 10)),
        "chance_of_loss": float((profit < 0).mean()),
        "crops_used": int(sum(1 for v in x if v > TOL)),
    }


def optimize(crops: list[CropInput], limits: Limits, risk: str = "profit", scenarios: int = 500) -> Result:
    result = _solve(crops, limits, risk, scenarios, RISK_WEIGHT.get(risk, 1.0))
    if risk == "safe" and result.status == "optimal" and not result.risk["crops_used"]:
        for weight in SAFE_STEPS:
            other = _solve(crops, limits, risk, scenarios, weight)
            if other.status == "optimal" and other.risk["crops_used"]:
                other.message = ("Every crop mix can lose money in a bad season. This one loses the least for what it "
                                 "can earn. Planting a smaller area is safer still.")
                return other
    return result


def _solve(crops: list[CropInput], limits: Limits, risk: str, scenarios: int, w: float) -> Result:
    if not crops:
        return Result("infeasible", "No crops to plan.")
    if limits.land <= 0:
        return Result("infeasible", "Land must be more than zero.")
    if limits.budget < 0:
        return Result("infeasible", "Budget cannot be negative.")
    if not 0 < limits.max_share <= 1:
        return Result("infeasible", "Maximum share per crop must be between 0 and 100%.")
    if risk not in RISK_WEIGHT:
        return Result("error", f"Unknown risk choice '{risk}'.")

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

    m = A_ub.shape[0]
    if w < 1:
        # Extra variables: eta (free) and u_s >= 0 for each simulated season.
        S = scenarios
        P = simulated_profit_per_ha(crops, S, seed=11)
        c = np.concatenate([-w * np.array([cr.net_per_ha for cr in crops]), [-(1 - w)],
                            np.full(S, (1 - w) / (TAIL * S))])
        A_ub = np.vstack([np.hstack([A_ub, np.zeros((m, 1 + S))]),
                          np.hstack([-P, np.ones((S, 1)), -np.eye(S)])])
        b_ub = np.concatenate([b_ub, np.zeros(S)])
        bounds = bounds + [(None, None)] + [(0.0, None)] * S

    try:
        res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
    except Exception as exc:  # pragma: no cover - defensive
        return Result("error", f"Solver error: {exc}")

    if res.status == 2:
        return Result("infeasible", "No plan fits these limits. Lower the minimum areas or raise budget, water or labour.")
    if res.status != 0:
        return Result("error", f"Solver stopped: {res.message}")

    x = np.where(np.abs(res.x[:n]) < TOL, 0.0, res.x[:n])
    A_ub, b_ub, bounds = A_ub[:m, :n], b_ub[:m], bounds[:n]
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
            # Extra value of one more unit of this resource for the chosen goal (NPR of
            # expected profit when risk="profit"); 0 if not limiting.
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
    can_grow = [cr for cr, (_, hi) in zip(crops, bounds) if hi > TOL]
    if not can_grow:
        msg = "None of these crops can be planted on this farm in this season, see the reason for each crop below."
    elif not np.any(x > TOL) and any(cr.net_per_ha > 0 for cr in can_grow) and any(
            b_ub[i] <= TOL and any(A_ub[i][j] > 0 for j, cr in enumerate(crops) if cr in can_grow) for i in range(m)):
        msg = "There is no budget, water, labour or irrigated land to plant with, so the plan is empty. Check your limits."
    elif revenue - cost <= TOL:
        msg = ("No crop is expected to make a profit with these assumptions, so the best plan is to plant nothing."
               if risk == "profit" else
               "Every crop mix loses money in a bad season with these assumptions, so the safest plan is to plant nothing.")
    return Result(
        "optimal", msg, allocations, revenue=float(revenue), cost=float(cost),
        profit=float(revenue - cost), usage=usage, checks_passed=True,
        risk={"goal": risk, **risk_summary(crops, x)},
    )
