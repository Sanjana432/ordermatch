# OrderMatch

OrderMatch replays limit-order traffic through a price-time matching engine. The browser shows FIFO positions, partial fills, resting prices, and canceled or rejected events.

## Run it

Use Python 3.11 or later from this repository. No third-party packages are needed.

```console
python -m ordermatch serve
python -m unittest discover -s tests -v
```

Open [OrderMatch](http://127.0.0.1:8162/).

- **Same prices, FIFO.** Advance one event from the initial screen. A six-unit buy takes four units from the first ask and two from the second ask at the same price. Three units remain on the second ask.
- **Sweep multiple prices.** Advance one event. A buy at 103 takes the ask at 101 first, then the ask at 103. Its unfilled units become a bid at 103.
- **Cancel and reject.** A cancel removes the first bidder, so the second bidder receives the next fill. Reusing a canceled order ID is rejected.

Use the event slider to inspect any point. The custom replay editor accepts up to 96 events and starts a fresh book for each input.

## Replay from the terminal

```console
python -m ordermatch replay --scenario sweep
python -m ordermatch replay --file events.json
```

The file is a JSON array. Prices are integer ticks and quantities are integer units.

```json
[
  {"type":"limit","id":"S-1","side":"sell","price":101,"quantity":7},
  {"type":"limit","id":"B-1","side":"buy","price":103,"quantity":4},
  {"type":"cancel","id":"S-1"}
]
```

The JSON report starts with the empty book and records a snapshot, outcome, and any trades for each event. Rejections are recorded and later events still replay.

## Matching and state

Each side has a heap of prices and an insertion-ordered map of resting orders per price. A second map locates active orders by ID for cancellation. Removing the last order at a price clears its level. The heap discards empty prices when they reach the top. Partially filled makers keep their queue position. A marketable limit matches at the resting price while an opposite order is within its price limit. Event order is the logical arrival time. [Example venue rules for price-time and resting-price execution](https://www.coinbase.com/en-de/legal/eea/order-execution-policy)

The tests verify duplicate and invalid order handling, FIFO, price priority, order conservation under mixed traffic, and deterministic replay. Full snapshots favor inspection. A higher-throughput service could publish book deltas from a sequenced event log and reconstruct state from periodic checkpoints.

The simulator models one synthetic instrument with resting limit orders and cancels. It has no accounts, fees, live routing, or settlement. In-memory state is recreated from the supplied events.

[Engineering walkthrough](ENGINEERING.md) covers a reproducible comparison, the expected evidence, and the model boundary.
