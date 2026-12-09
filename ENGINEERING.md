# Engineering walkthrough

## Reproduce the comparison

Use the [README setup](README.md) to start the bundled demo and run the checks.

Replay equal-price orders, one partial fill, and a cancellation. Follow the book after each event in FIFO mode.

## Verify the result

Earlier orders at the same price fill first. Executed quantity plus remaining or cancelled shares should account for every accepted unit.

## Explain the tradeoff

The book models a single deterministic ordered event stream. Multi-market routing, trading halts, and exchange-specific order semantics require additional state transitions.
