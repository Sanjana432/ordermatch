from collections import Counter
from copy import deepcopy
import json
from random import Random
import unittest

from ordermatch.__main__ import strict_json
from ordermatch.engine import OrderBook, replay
from ordermatch.examples import SCENARIOS, cancel, limit


class MatchTests(unittest.TestCase):
    def test_equal_prices_fill_fifo_and_keep_partial_maker(self):
        report = replay(SCENARIOS["fifo"]["commands"])
        step = report["frames"][4]
        fills = step["outcome"]["trades"]
        self.assertEqual([(f["maker"], f["quantity"], f["price"]) for f in fills],
                         [("S-first", 4, 102), ("S-second", 2, 102)])
        self.assertEqual(step["book"]["asks"][0]["orders"], [{"id": "S-second", "quantity": 3}])
        self.assertEqual(step["outcome"]["remaining"], 0)

    def test_best_prices_fill_before_older_worse_price(self):
        frames = replay(SCENARIOS["sweep"]["commands"])["frames"]
        step = frames[4]
        fills = step["outcome"]["trades"]
        self.assertEqual([(f["maker"], f["price"], f["quantity"]) for f in fills],
                         [("S-101", 101, 2), ("S-103", 103, 3)])
        self.assertEqual(step["outcome"]["status"], "partially_filled")
        self.assertEqual(step["book"]["bids"][0]["orders"], [{"id": "B-sweep", "quantity": 3}])
        self.assertEqual(step["book"]["asks"][0]["price"], 105)
        self.assertEqual(frames[5]["outcome"]["trades"][0]["price"], 103)

    def test_invalid_and_reused_ids_leave_runnable_book_unchanged(self):
        book = OrderBook()
        book.execute(limit("B", "buy", 105, 10))
        before = book.snapshot()
        bad = [limit("B", "sell", 100, 20), limit("A", "sell", 100, True),
               limit("A", "sell", 100.5, 4), {**cancel("B"), "quantity": 1},
               {}, None, cancel("unknown")]
        for command in bad:
            self.assertEqual(book.execute(command)["status"], "rejected")
            self.assertEqual(book.snapshot(), before)
        self.assertEqual(book.execute(limit("A", "sell", 100, 4))["status"], "filled")
        self.assertEqual(book.execute(cancel("B"))["cancelled_quantity"], 6)
        self.assertEqual(book.execute(limit("B", "sell", 99, 4))["status"], "rejected")

    def test_leaving_and_readding_a_price_preserves_fifo(self):
        commands = [limit("S0", "sell", 10, 6), cancel("S0"), limit("S1", "sell", 10, 2),
                    limit("S2", "sell", 10, 4), limit("B1", "buy", 10, 3),
                    cancel("S2"), limit("S3", "sell", 10, 2), limit("B2", "buy", 11, 2)]
        frames = replay(commands)["frames"]
        self.assertEqual([f["maker"] for f in frames[5]["outcome"]["trades"]], ["S1", "S2"])
        self.assertEqual(frames[8]["outcome"]["trades"][0]["maker"], "S3")
        self.assertEqual(frames[8]["book"]["open_orders"], 0)

    def test_conservation_and_no_crossed_book_through_mixed_replay(self):
        random = Random(112)
        book = OrderBook()
        submitted, filled, cancelled = Counter(), Counter(), Counter()
        for step in range(240):
            if book.active and random.random() < .24:
                identifier = random.choice(tuple(book.active))
                event = cancel(identifier)
            else:
                identifier = f"O-{step}"
                amount = random.randint(1, 25)
                event = limit(identifier, random.choice(("buy", "sell")), random.randint(95, 105), amount)
                submitted[identifier] = amount
            outcome = book.execute(event)
            self.assertNotEqual(outcome["status"], "rejected")
            cancelled[identifier] += outcome.get("cancelled_quantity", 0)
            for fill in outcome["trades"]:
                for role in ("maker", "taker"):
                    filled[fill[role]] += fill["quantity"]
            state = book.snapshot()
            if state["spread"] is not None:
                self.assertGreater(state["spread"], 0)
            for order_id, quantity in submitted.items():
                open_quantity = book.active[order_id].remaining if order_id in book.active else 0
                self.assertEqual(quantity, filled[order_id] + cancelled[order_id] + open_quantity)

    def test_replay_is_deterministic_and_preserves_inputs(self):
        for example in SCENARIOS.values():
            events = deepcopy(example["commands"])
            first = replay(events)
            second = replay(events)
            self.assertEqual(first, second)
            self.assertEqual(events, example["commands"])
            self.assertEqual(first["frames"][0]["book"]["open_orders"], 0)

    def test_bad_input_and_frames_are_safe_to_export(self):
        with self.assertRaises(ValueError):
            replay([{}] * 97)
        with self.assertRaises(ValueError):
            replay({"commands": []})
        commands = strict_json('[{"type":"limit","id":"A","side":"buy","price":1e999,"quantity":1}]')
        report = replay(commands)
        self.assertEqual(report["frames"][1]["outcome"]["status"], "rejected")
        json.dumps(report, allow_nan=False)
        with self.assertRaises(ValueError):
            strict_json("[NaN]")
