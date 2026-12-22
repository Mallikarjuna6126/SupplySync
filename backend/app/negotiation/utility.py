"""Normalized multi-attribute utility functions and concession schedules.

All utility outputs are strictly normalized into [0.0, 1.0]. Division-by-zero,
negative values, and degenerate intervals are handled safely.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    """Restrict a numeric value to the closed interval [low, high]."""
    if value < low:
        return low
    if value > high:
        return high
    return float(value)


@dataclass
class UtilityWeights:
    """Configurable preference weights for price, quantity, and delivery.

    Weights are validated/normalized so that w_price + w_quantity + w_delivery == 1.0.
    """

    price: float
    quantity: float
    delivery: float

    def normalized(self) -> Tuple[float, float, float]:
        """Return safely normalized weights that sum to 1.0."""
        p = max(0.0, float(self.price))
        q = max(0.0, float(self.quantity))
        d = max(0.0, float(self.delivery))
        total = p + q + d
        if total <= 0.0:
            return (1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)
        return (p / total, q / total, d / total)


def seller_price_utility(
    price: float,
    reservation_price: float,
    aspiration_price: float,
) -> float:
    """Compute normalized price utility for a selling agent.

    Formula:
        U_price = clamp((P - reservation_price) / (aspiration_price - reservation_price), 0, 1)
    """
    if price < reservation_price:
        return 0.0
    denom = aspiration_price - reservation_price
    if denom <= 1e-9:
        return 1.0 if price >= reservation_price else 0.0
    return clamp((price - reservation_price) / denom, 0.0, 1.0)


def buyer_price_utility(
    price: float,
    reservation_price: float,
    aspiration_price: float,
) -> float:
    """Compute normalized price utility for a buying agent.

    Formula:
        U_price = clamp((reservation_price - P) / (reservation_price - aspiration_price), 0, 1)
    """
    if price > reservation_price:
        return 0.0
    denom = reservation_price - aspiration_price
    if denom <= 1e-9:
        return 1.0 if price <= reservation_price else 0.0
    return clamp((reservation_price - price) / denom, 0.0, 1.0)


def quantity_utility(
    proposed_qty: int,
    target_qty: int,
    max_feasible_qty: int,
) -> float:
    """Compute normalized quantity utility relative to the agent's target.

    - Quantity exceeding `max_feasible_qty` yields 0.0.
    - When `target_qty <= 0`, zero quantity satisfies the target (1.0).
    - Otherwise scales linearly toward `target_qty` and penalizes excess lightly.
    """
    if proposed_qty < 0:
        return 0.0
    if proposed_qty > max_feasible_qty:
        return 0.0
    if target_qty <= 0:
        return 1.0 if proposed_qty == 0 else 0.0
    if proposed_qty <= target_qty:
        return clamp(proposed_qty / float(target_qty), 0.0, 1.0)
    # Slight penalty for over-delivery beyond target
    excess_ratio = (proposed_qty - target_qty) / float(max(target_qty, 1))
    return clamp(1.0 - 0.5 * excess_ratio, 0.0, 1.0)


def seller_delivery_utility(
    proposed_delivery: int,
    min_delivery: int,
    preferred_delivery: int,
) -> float:
    """Compute normalized delivery utility for a seller (prefers longer lead time).

    - Faster than `min_delivery` is infeasible (0.0).
    - At or longer than `preferred_delivery` gives full utility (1.0).
    """
    if proposed_delivery < min_delivery:
        return 0.0
    denom = preferred_delivery - min_delivery
    if denom <= 0:
        return 1.0
    return clamp((proposed_delivery - min_delivery) / float(denom), 0.0, 1.0)


def buyer_delivery_utility(
    proposed_delivery: int,
    preferred_delivery: int,
    max_delivery: int,
) -> float:
    """Compute normalized delivery utility for a buyer (prefers shorter lead time).

    - Slower than `max_delivery` is infeasible (0.0).
    - At or faster than `preferred_delivery` gives full utility (1.0).
    """
    if proposed_delivery <= 0 or proposed_delivery > max_delivery:
        return 0.0
    denom = max_delivery - preferred_delivery
    if denom <= 0:
        return 1.0 if proposed_delivery <= max_delivery else 0.0
    return clamp((max_delivery - proposed_delivery) / float(denom), 0.0, 1.0)


def total_utility(
    u_price: float,
    u_quantity: float,
    u_delivery: float,
    weights: UtilityWeights,
) -> Tuple[float, Dict[str, float]]:
    """Compute weighted overall utility U_total = w1*U_p + w2*U_q + w3*U_d."""
    w_p, w_q, w_d = weights.normalized()
    up = clamp(u_price)
    uq = clamp(u_quantity)
    ud = clamp(u_delivery)
    score = clamp(w_p * up + w_q * uq + w_d * ud)
    breakdown = {
        "u_price": round(up, 4),
        "u_quantity": round(uq, 4),
        "u_delivery": round(ud, 4),
        "u_total": round(score, 4),
    }
    return score, breakdown


def concession_fraction(
    current_round: int,
    maximum_rounds: int,
    concession_power: float = 1.0,
) -> float:
    """Compute time-dependent concession fraction in [0.0, 1.0].

    Formula:
        concession_fraction = (current_round / maximum_rounds) ** concession_power

    Higher `concession_power` (>1) represents a Boulware (firm) negotiator that
    concedes slowly until later rounds; lower (<1) concedes more quickly.
    """
    if maximum_rounds <= 0:
        return 1.0
    power = max(0.1, float(concession_power))
    progress = clamp(current_round / float(maximum_rounds), 0.0, 1.0)
    return clamp(progress ** power, 0.0, 1.0)
