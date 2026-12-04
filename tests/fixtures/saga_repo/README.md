# Synthetic fixture: `saga`

The team project plan says:

> If a pattern has no real instances in our target repos, its owner adds a small
> synthetic test fixture and reports that pattern separately.

Neither PetClinic (dev set) nor the course repo (held-out, week 6 removed its saga) has a
saga, so this small fake repo stands in for one. It is **not ground truth**, and that's why
it sits under `tests/fixtures/` instead of `ground_truth/`.

- `labels.json` was **written by the rule owner (C)**, from the same guideline the rule
  follows. So the fixture score shows that the code behaves as intended. It is **not** a
  measure of real accuracy.
- Report its numbers separately from PetClinic and from the held-out test set.

## Contents

| Service | Label | Why |
|---|---|---|
| `orders-service` | saga | Orchestration: `PlaceOrder.place()` charges payments, tries to reserve stock, and refunds the charge if that fails. `placeExpress()` compensates through `compensate()` |
| `shipping-service` | saga | Choreography starter: publishes `shipment-requested` from an HTTP request, and cancels the shipment on `delivery-failed` |
| `travel-service` | saga | Axon `@Saga` |
| `warehouse-service` | none | Compensates on `delivery-failed`, but only reacts to events: a choreography participant gets no label. It publishes through a `private emit()` that only its listeners call, which doesn't make it a starter |
| `payments-service` | none | A local `@Transactional` whose `catch` rolls back a transaction: not a saga |
| `rewards-service` | none | Reverses points on `payment-failed`, but only reacts to events. Its listeners publish through a separate `RewardEventPublisher` class whose public methods nothing else calls, which doesn't make it a starter either |
| `pricing-service` | none | Two steps whose `catch` only releases a semaphore permit, and two steps whose `catch` only cancels a `Future` on timeout: housekeeping, not compensation |
| `reports-service` | none | Calls two services read-only and only logs on failure (like PetClinic's api-gateway); a commented-out `@Saga` |

## Score it

```sh
uv run python -m tc_detector.rules.resilience.saga tests/fixtures/saga_repo \
    --repo-name saga-fixture --commit 0000000000000000000000000000000000000000 \
    > /tmp/saga-fixture.jsonl
uv run python -m tc_detector.eval.score --candidates /tmp/saga-fixture.jsonl \
    --labels tests/fixtures/saga_repo/labels.json
```

The Java files don't compile, and they don't need to. The rule only parses their text.
