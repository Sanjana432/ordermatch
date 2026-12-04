"""Fixtures for queue priority, price priority, and rejected requests."""
def limit(identifier, side, price, quantity):
    return {"type": "limit", "id": identifier, "side": side, "price": price, "quantity": quantity}


def cancel(identifier):
    return {"type": "cancel", "id": identifier}


SCENARIOS = {
    "fifo": {
        "title": "Same price, different arrival times",
        "description": "Advance to event 4. The buy takes all 4 units from S-first and 2 from S-second, even though both asks have the same price.",
        "start": 3,
        "commands": [
            limit("B-base", "buy", 99, 7),
            limit("S-first", "sell", 102, 4),
            limit("S-second", "sell", 102, 5),
            limit("B-taker", "buy", 103, 6),
            cancel("S-second"),
            limit("S-return", "sell", 102, 3),
            limit("S-cross", "sell", 98, 2),
            limit("B-taker", "buy", 103, 1),
        ],
    },
    "sweep": {
        "title": "One order, multiple prices",
        "description": "Advance to event 4. The buy takes the 101 ask before the earlier 103 ask. The 105 ask is outside its limit.",
        "start": 3,
        "commands": [
            limit("S-103", "sell", 103, 3),
            limit("S-105", "sell", 105, 5),
            limit("S-101", "sell", 101, 2),
            limit("B-sweep", "buy", 103, 8),
            limit("S-next", "sell", 100, 2),
            limit("B-finish", "buy", 105, 3),
        ],
    },
    "cancel": {
        "title": "Cancel and reject",
        "description": "Cancel B-first before the sell arrives. B-second receives the fill. Reusing the canceled ID and canceling it again are both rejected.",
        "start": 2,
        "commands": [
            limit("B-first", "buy", 100, 4),
            limit("B-second", "buy", 100, 5),
            cancel("B-first"),
            limit("S-taker", "sell", 99, 2),
            limit("B-first", "buy", 100, 2),
            cancel("B-first"),
            limit("S-invalid", "sell", 100, 0),
        ],
    },
}
