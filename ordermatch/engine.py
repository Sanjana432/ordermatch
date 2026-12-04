"""Single-symbol, single-threaded limit order book."""
from collections import OrderedDict
from dataclasses import dataclass
from heapq import heappop, heappush
import re

MAX_COMMANDS = 96
MAX_PRICE = 1_000_000
MAX_QUANTITY = 100_000
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,23}")


@dataclass
class Order:
    id: str
    side: str
    price: int
    remaining: int


class Side:
    def __init__(self, direction):
        self.direction = direction
        self.levels = {}
        self.prices = []
        self.queued_prices = set()

    def add(self, order):
        price = order.price
        self.levels.setdefault(price, OrderedDict())[order.id] = order
        if price not in self.queued_prices:
            heappush(self.prices, price * self.direction)
            self.queued_prices.add(price)

    def remove(self, order):
        level = self.levels[order.price]
        del level[order.id]
        if not level:
            del self.levels[order.price]

    def best(self):
        while self.prices:
            price = self.prices[0] * self.direction
            if price in self.levels:
                return next(iter(self.levels[price].values()))
            heappop(self.prices)
            self.queued_prices.remove(price)
        return None

    def depth(self):
        rows = []
        for price in sorted(self.levels, reverse=self.direction < 0):
            orders = self.levels[price].values()
            rows.append({
                "price": price,
                "quantity": sum(order.remaining for order in orders),
                "orders": [{"id": order.id, "quantity": order.remaining} for order in orders],
            })
        return rows


class OrderBook:
    def __init__(self):
        self.sides = {"buy": Side(-1), "sell": Side(1)}
        self.active = {}
        self.seen = set()
        self.trade_count = 0
        self.traded_quantity = 0

    def _remove(self, order):
        self.sides[order.side].remove(order)
        del self.active[order.id]

    def _submit(self, command):
        identifier = command["id"]
        side = command["side"]
        price = command["price"]
        quantity = command["quantity"]
        if identifier in self.seen:
            raise ValueError(f"Order ID {identifier} has already been used.")
        self.seen.add(identifier)
        opposite = self.sides["sell" if side == "buy" else "buy"]
        incoming = Order(identifier, side, price, quantity)
        trades = []
        while incoming.remaining and (resting := opposite.best()) is not None:
            crosses = price >= resting.price if side == "buy" else price <= resting.price
            if not crosses:
                break
            filled = min(resting.remaining, incoming.remaining)
            resting.remaining -= filled
            incoming.remaining -= filled
            self.trade_count += 1
            self.traded_quantity += filled
            trades.append({"trade": self.trade_count, "maker": resting.id, "taker": identifier,
                           "side": side, "price": resting.price, "quantity": filled,
                           "maker_remaining": resting.remaining, "taker_remaining": incoming.remaining})
            if not resting.remaining:
                self._remove(resting)
        if incoming.remaining:
            self.sides[side].add(incoming)
            self.active[identifier] = incoming
        status = "filled"
        if incoming.remaining:
            status = "partially_filled" if trades else "rested"
        return {"status": status, "order_id": identifier, "remaining": incoming.remaining,
                "reason": None, "trades": trades}

    def execute(self, raw):
        """Validate a command and return its outcome without raising on a rejection."""
        try:
            command = validate(raw)
            if command["type"] == "limit":
                return self._submit(command)
            identifier = command["id"]
            order = self.active.get(identifier)
            if order is None:
                raise ValueError(f"Order {identifier} is not open.")
            self._remove(order)
            return {"status": "cancelled", "order_id": identifier, "remaining": 0,
                    "cancelled_quantity": order.remaining, "reason": None, "trades": []}
        except ValueError as error:
            return {"status": "rejected", "order_id": None, "remaining": None,
                    "reason": str(error), "trades": []}

    def snapshot(self):
        bids, asks = [self.sides[side].depth() for side in ("buy", "sell")]
        return {"bids": bids, "asks": asks, "open_orders": len(self.active),
                "spread": asks[0]["price"] - bids[0]["price"] if bids and asks else None,
                "trade_count": self.trade_count, "traded_quantity": self.traded_quantity}


def validate(command):
    if not isinstance(command, dict):
        raise ValueError("Each event must be an object.")
    kind = command.get("type")
    keys = {"type", "id"}
    if kind == "limit":
        keys.update(("side", "price", "quantity"))
    elif kind != "cancel":
        raise ValueError("Event type must be limit or cancel.")
    if set(command) != keys:
        raise ValueError(f"Use exactly these fields for a {kind} event: {', '.join(sorted(keys))}.")
    identifier = command["id"]
    if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier):
        raise ValueError("Order IDs use 1–24 ASCII letters, numbers, underscores, or hyphens and start with a letter or number.")
    if kind == "limit":
        if command["side"] not in ("buy", "sell"):
            raise ValueError("Side must be buy or sell.")
        for field, maximum in (("price", MAX_PRICE), ("quantity", MAX_QUANTITY)):
            value = command[field]
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError(f"{field.capitalize()} must be a whole number from 1 to {maximum:,}.")
    return command


def replay(commands):
    if not isinstance(commands, list) or len(commands) > MAX_COMMANDS:
        raise ValueError(f"Provide a list of up to {MAX_COMMANDS} replay events.")
    book = OrderBook()
    frames = [{"step": 0, "command": None, "outcome": None, "book": book.snapshot()}]
    for step, command in enumerate(commands, 1):
        result = book.execute(command)
        preview = {}
        if isinstance(command, dict):
            for field in ("type", "id", "side", "price", "quantity"):
                value = command.get(field)
                if isinstance(value, str):
                    preview[field] = value[:40]
                elif type(value) is int:
                    preview[field] = value
        frames.append({"step": step, "command": preview, "outcome": result, "book": book.snapshot()})
    return {"frames": frames, "events": len(commands), "total_trades": book.trade_count,
            "traded_quantity": book.traded_quantity}
