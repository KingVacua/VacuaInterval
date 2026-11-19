"""Closed-loop economy sandbox: goods, markets, wages, conserved ledger.

Money is conserved: balances only change through transfer(), plus explicit
mint entries that are logged. Prices move with stock vs. demand.
OPEN simulation only: no story clock, no canon authority.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List

@dataclass
class Market:
    mid: str
    base_price: Dict[str, float]
    stock: Dict[str, float]
    demand: Dict[str, float]

    def price(self, good: str) -> float:
        s, d = max(self.stock.get(good, 0.0), 0.1), max(self.demand.get(good, 0.0), 0.1)
        return round(self.base_price[good] * min(max(d / s, 0.5), 3.0), 4)

@dataclass
class Ledger:
    balances: Dict[str, float] = field(default_factory=dict)
    log: List[dict] = field(default_factory=list)
    minted: float = 0.0

    def mint(self, who: str, amt: float, why: str) -> None:
        if amt <= 0: raise ValueError("mint must be positive")
        self.balances[who] = self.balances.get(who, 0.0) + amt
        self.minted += amt
        self.log.append({"op": "mint", "to": who, "amt": amt, "why": why})

    def transfer(self, a: str, b: str, amt: float, why: str) -> None:
        if amt <= 0: raise ValueError("amount must be positive")
        if self.balances.get(a, 0.0) + 1e-9 < amt: raise ValueError(f"{a} cannot afford {amt}")
        self.balances[a] -= amt
        self.balances[b] = self.balances.get(b, 0.0) + amt
        self.log.append({"op": "transfer", "from": a, "to": b, "amt": amt, "why": why})

    def total(self) -> float:
        return round(sum(self.balances.values()), 6)

def buy(m: Market, led: Ledger, buyer: str, seller: str, good: str, qty: float) -> float:
    if m.stock.get(good, 0.0) < qty: raise ValueError("insufficient stock")
    cost = round(m.price(good) * qty, 4)
    led.transfer(buyer, seller, cost, f"{m.mid}:{good}x{qty}")
    m.stock[good] -= qty
    m.demand[good] = m.demand.get(good, 0.0) + qty * 0.1
    return cost

def restock(m: Market, led: Ledger, seller: str, supplier: str, good: str, qty: float) -> None:
    cost = round(m.base_price[good] * qty * 0.6, 4)
    led.transfer(seller, supplier, cost, f"restock {good}x{qty}")
    m.stock[good] = m.stock.get(good, 0.0) + qty

def pollution_from(output: float, scale: float = 100.0) -> float:
    """Economy -> ecosystem coupling, capped to 0..1."""
    return round(min(max(output / scale, 0.0), 1.0), 4)
