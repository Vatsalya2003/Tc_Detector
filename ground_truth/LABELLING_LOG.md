# Labelling log

Records labelling outcomes per repo, including outcomes that produce no labels,
which the label files can't show. Changes to individual labels after a freeze
go in the change log at the bottom of [GUIDELINES.md](GUIDELINES.md).

Newest entries first.

---

## 2026-11-30: cs6510-checkout-microservices @ 241caa7

- **Repo:** `cs6510-checkout-microservices` at `241caa78568f1fb19056b85d318adfd07f8326b0`
  (path `week6-events`), the held-out test set.
- **Who:** labeller B (Abhishek), Job C: primary labeller for Person C's patterns, labelling from GUIDELINES.md only.
  Done before looking at any rule or Claude output.
- **Scope:** all 8 services found by the scanner (listed in the 2026-11-27 entry below).

| Pattern | Labels | Outcome |
|---|---|---|
| `circuit-breaker-retry` | 0 | No Resilience4j, breaker, `@Retry`/`@Retryable` or retry filter in any `pom.xml`, config or code. Near-misses skipped, all in `service-support`: `QueryClient` has a timeout but no retry or breaker (the guideline's "timeout alone" negative). `ConsumerLoop` re-runs a failed batch of its own local handling, which is not a call to another service. `TopicBootstrap` and `CatalogTopicReader` are startup wait loops on the broker and the catalog topic. |
| `health-checks` | 0 | No `spring-boot-starter-actuator`, `HealthIndicator`, health endpoint or probe in any service. The only health checks are in the root `docker-compose.yml`, which is outside any service (known limitation). |
| `saga` | 0 | No labels. Week 6 removed week 5's saga: `TransactionApplication` and `BasketStatus` say the stock writer now applies a whole basket in one step, so there's nothing to compensate. A `CANCELLED` basket is a status, not an undo step. |

- **No rule run:** no rule output for this repo was looked at.
- **Consequence:** the `automation` category has no positive instances in the test set, so its recall can't be measured.
  `modularity` has none from `saga`. Whether it has any depends on B's `event-schema-versioning` labels (A is primary).
- **Job C is finished:** with 0 primary labels there's nothing for A to sample and nothing for D to tie-break.
- **Still no label file:** none was created, because A's primary labels for B's patterns and C's primary labels for D's patterns are still outstanding.

---

## 2026-11-30: spring-petclinic-microservices @ e8b747a

- **Repo:** `spring-petclinic-microservices` at `e8b747ab522721076cacb5cf688eb8a54ba8c5c9`, the dev set.
- **Who:** labeller B (Abhishek), primary labeller for Person C's patterns, labelling from GUIDELINES.md only.
  Done before looking at any rule or Claude output.
- **Scope:** all 8 services.

| Pattern | Labels | Outcome |
|---|---|---|
| `circuit-breaker-retry` | 4 | All in `api-gateway`: the default `CircuitBreaker` + `Retry` filters, the genai route breaker, `cbFactory.create`/`run` in `ApiGatewayController`, and the default Resilience4j config bean. `genai-service` has the resilience4j starter in `pom.xml` but never uses it, so it gets no label. |
| `health-checks` | 5 | `api-gateway`, `customers-service`, `genai-service`, `vets-service`, `visits-service`: each declares `spring-boot-starter-actuator`. No custom `HealthIndicator` and no in-service probes. `admin-server`, `config-server` and `discovery-server` declare no actuator, so they get no labels. |
| `saga` | 0 | No labels. No cross-service writes with compensation. The only near-miss is `genai-service` `VectorStoreController` `@EventListener`, which loads data at startup and isn't a saga. |

---

## 2026-11-27: cs6510-checkout-microservices @ 241caa7

- **Repo:** `cs6510-checkout-microservices` at `241caa78568f1fb19056b85d318adfd07f8326b0`
  (path `week6-events`), the held-out test set.
- **Who:** labeller D (Karan), Job A: primary labeller for Person A's patterns. Completed 2026-11-27.
- **Scope:** all 8 services found by the scanner: `analytics-service`, `architecture-tests`,
  `catalog-service`, `contracts`, `gateway`, `inventory-service`, `service-support`,
  `transaction-service`.

| Pattern | Labels | Outcome |
|---|---|---|
| `distributed-tracing` | 0 | Verdict for all 8 services: no tracing dependency, config or instrumentation in `pom.xml`, `application.properties` or code. No labels, per "Patterns the repo doesn't have" (matches PetClinic, which recorded no `false` tracing labels). |
| `structured-logging` | 0 | No labels. Near-miss skipped: `service-support` `QueryClient.java` / `QueryResponder.java` use a correlation-id Kafka header for request/reply routing, but it is not propagated to logs (no MDC, no structured/JSON log output). |
| `custom-metrics` | 0 | No labels. |

- **No rule run:** no rule had been run on this repo when these labels were made.
  There were no course-repo files in `results/` or on any branch. Only the scanner was run, with output kept out of the repo.
- **Consequence:** the `observability` category has zero positive instances in the test set,
  so test-set recall for it can't be measured.
- **Pending:**
  - Job B (D as second labeller for B's patterns): waiting on primary labels from A.
  - Job C (D as tie-breaker for C's patterns): waiting on primary (B) and second (A) labels.
  - No label file for this repo exists yet, and none was created, so the eval and the sampler
    don't treat the test set as finished.
