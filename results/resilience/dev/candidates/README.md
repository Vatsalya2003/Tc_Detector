# Resilience candidates (development set)

Inputs for Experiment 1 and the `stage3-resilience-v1` / `v2` comparison. Development set
only: nothing here comes from the held-out repo.

- `petclinic.jsonl`: the 9 candidates `tc-rules-resilience` finds on PetClinic at `e8b747a`
  (4 `circuit-breaker-retry`, 5 `health-checks`). `saga` finds none: PetClinic has no saga.
- `saga-fixture.jsonl`: the 3 `saga` candidates on the synthetic fixture
  `tests/fixtures/saga_repo` (labels written by the rule owner, so report them separately).
- `negatives.jsonl`: 10 hand-made wrong candidates (`repo: resilience-negatives`), one per
  "doesn't count" case in GUIDELINES.md or a rule's documented exclusions. Each should be
  rejected. The snippets follow each rule's snippet format, and use real PetClinic lines
  wherever the guideline points at real code.

| # | Pattern | Where | Why it isn't credit | Source |
|---|---|---|---|---|
| 1 | circuit-breaker-retry | api-gateway `VetsLookup.java` (made up) | `.timeout(...)` alone: fails fast, no retry or breaker | GUIDELINES negative example |
| 2 | circuit-breaker-retry | api-gateway `FallbackController.java` 12-17 (real) | a fallback endpoint on its own | GUIDELINES edge case |
| 3 | circuit-breaker-retry | genai-service `pom.xml` 66-69 (real) | resilience4j dependency that nothing in the service uses | rule exclusion |
| 4 | circuit-breaker-retry | root `docker-compose.yml` 9-13 (real) | `retries:` in a root compose healthcheck, outside every service | GUIDELINES edge case |
| 5 | health-checks | config-server (real) | no actuator; only the root compose file curls it | GUIDELINES negative example |
| 6 | health-checks | discovery-server (made up lines) | `management.*` health settings and a metrics endpoint, no actuator | rule exclusion |
| 7 | saga | api-gateway `ApiGatewayController.java` 54-66 (real) | reads from two services, no undo step | GUIDELINES negative example |
| 8 | saga | payments-service (saga fixture) | local `@Transactional` whose catch rolls back | GUIDELINES edge case |
| 9 | saga | pricing-service (saga fixture) | catch only releases a semaphore permit | rule exclusion (#53 review) |
| 10 | saga | warehouse-service (saga fixture) | choreography participant: only reacts and compensates | GUIDELINES edge case |

Caveat: the negatives and the v2 prompt's "What is NOT credit" list come from the same
guideline, so v2 rejecting them shows it follows the guideline, not how it does on new code.
