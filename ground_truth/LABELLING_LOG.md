# Labelling log

Records labelling outcomes per repo, including outcomes that produce no labels,
which the label files can't show. Changes to individual labels after a freeze
go in the change log at the bottom of [GUIDELINES.md](GUIDELINES.md).

Newest entries first.

---

## 2026-12-06: spring-cloud-demo @ 736c72a (agreement sample)

- **Sample:** `spring-cloud-demo-agreement.json`, seed 2026, 2 of 6 `externalised-config` labels (#84).
  Second labeller: B, for D's pattern, answered and committed before opening `spring-cloud-demo.json`.
- **Merged:** both answers copied into `spring-cloud-demo.json` with `agreement merge`. 2 of 2 agree
  (`gateway-server`, `organization-service`), kappa n/a (every answer `true`). No tie-break needed.
- **Why B said true:** each service's `src/main/docker/run.sh` (lines 29-30) starts it with
  `spring.cloud.config.enabled=true` and `spring.config.import=optional:configserver:...`, and
  `config-server` serves `config/<service>/`. `application.yml` turns config off and comments the import
  out, for local runs only.
- **Held-out agreement, all repos:** course repo 4/4, Kafka repos 6/6, `spring-cloud-demo` 2/2: 12 of 12.

---

## 2026-12-06: distributed-transactions-kafka and spring-kafka-microservices-app (agreement samples)

- **Samples:** seed 2026 (#76). `distributed-transactions-kafka`: 4 of 9 labels. `spring-kafka-microservices-app`:
  2 of 5. Second labellers: A for C's patterns (#81), C for A's (#80), D for B's (#78), each answered
  before opening the label files.
- **Merged:** all 6 answers copied into the two label files with `agreement merge`. No disagreements,
  so no tie-break was needed.

| Repo | Group | Sampled | Agreed | Agreement | Kappa |
|---|---|---|---|---|---|
| `distributed-transactions-kafka` | `saga`, `health-checks`, `distributed-tracing`, `event-schema-versioning` | 4 | 4 | 1.00 | n/a |
| `spring-kafka-microservices-app` | `circuit-breaker-retry`, `structured-logging` | 2 | 2 | 1.00 | n/a |
| both | all | 6 | 6 | 1.00 | n/a |

- **Kappa is n/a:** every primary and second answer is `true` (GUIDELINES.md, "Agreement sample").
- **Saga compensation bug (noted by A, checked):** `order-service` `OrderManagementService.java` line 33
  sets the ROLLBACK source to `"PAYMENT"` or `"STOCK"`, but `payment-service` (line 47) and `stock-service`
  (line 48) compare it with `"payment"` and `"stock"`, case-sensitively. So on ROLLBACK both services undo
  their step, including the one that rejected and never made it. It's a defect in the compensation, not a
  missing one, so the `saga` label stays `true`.

---

## 2026-12-06: cs6510-checkout-microservices @ 241caa7 (agreement sample)

- **Sample:** `cs6510-checkout-microservices-agreement.json`, seed 2026, 4 of 12 labels (#66). Second labellers:
  B for D's `gateway` (1 row), D (Karan) for B's `immutable-data-contracts` (3 rows, #71).
- **Merged:** all 4 answers copied into `cs6510-checkout-microservices.json` with `agreement merge`.
  No disagreements, so no tie-break was needed.

| Group | Sampled | Agreed | Agreement | Kappa |
|---|---|---|---|---|
| all | 4 | 4 | 1.00 | n/a |
| `gateway` | 1 | 1 | 1.00 | n/a |
| `immutable-data-contracts` | 3 | 3 | 1.00 | n/a |

- **Kappa is n/a:** every primary and second answer is `true`, so kappa can't be computed (GUIDELINES.md,
  "Agreement sample"). Report the agreement.
- **The `gateway` row isn't blind:** B had seen C's `gateway` label while reviewing #61, before answering it.
  B checked it against the code (`gateway` `application.properties` lines 4-9: the only port; its controllers
  forward to the services) and answered `true`. Without that row: 3 of 3 agree, all D's blind answers.

---

## 2026-12-06: spring-cloud-demo @ 736c72a

- **Repo:** `spring-cloud-demo` at `736c72a9f72e6132478c78127413ecca2486aff6`, an added held-out repo
  (`role: test`) for the configurability gap. It replaces Piggy Metrics (#64, closed: our rules had
  been run on it before it was picked). Nobody ran our rules on this repo before labelling.
- **Scope: `externalised-config` only.** This repo was labelled for no other pattern, so it is scored
  only on `externalised-config` (`score.py --pattern externalised-config`).
- **Who:** Neil, primary labeller for Karan's patterns (`labeller: "C"` in the label file), labelling from
  GUIDELINES.md only. Done before looking at any rule, prompt or Claude output for this repo.
- **Services:** all 8 found by the scanner: `authentication-service-legacy`, `authentication-service-next`,
  `config-server`, `eureka-server`, `gateway-server`, `license-service`, `organization-service`,
  `zipkin-server`.

| Pattern | Labels | Outcome |
|---|---|---|
| `externalised-config` | 6 | `authentication-service-legacy`, `authentication-service-next`, `gateway-server`, `license-service`, `organization-service`, `zipkin-server`. Each loads its config from the config server when deployed: its `src/main/docker/run.sh` starts the app with `-Dspring.config.import=optional:configserver:$CONFIG_SERVER_URI`, and its Dockerfile runs that script (`CMD ./run.sh`). This is the guideline's signal, set as a JVM property at container start instead of in YAML. |

- **Near-misses skipped:**
  - Every `application.yml` has the same import commented out (`#  import: optional:configserver:http://dummy-configserver/`),
    so a service run locally without Docker uses only its local config. The labels follow the deployed setup.
  - `config-server` serves config to the others, but its own config is its local `application.yml`,
    the guideline's negative example.
  - `eureka-server` imports no config anywhere.
- **No rule run:** no rule, candidate or Claude output for this repo was looked at. Only the scanner and
  `git grep` searches were run, with output kept out of the repo.
- **Consequence:** `configurability` has positives in the test set (6, all `externalised-config`).
  `feature-flags` still has none: no candidate repo had a real app feature flag, only framework switches.
- **Pending:** agreement sample (seed 2026): Abhi is the second labeller for Karan's patterns.

---

## 2026-12-06: spring-kafka-microservices-app @ 5b747e4 (structured-logging, labeller D)

- **Repo:** `spring-kafka-microservices-app` at `5b747e44ccc0992556e1e14432957a18514455fd`, an added
  held-out repo (`role: test`).
- **Who:** labeller D (Karan), primary labeller for Person A's patterns, here `structured-logging` only,
  from GUIDELINES.md only. Done before looking at any rule, prompt or Claude output for this repo.
- **Scope:** `structured-logging` over all 7 services: `admin-server`, `api-gateway`, `discovery-server`,
  `inventory-service`, `notification-service`, `order-service`, `product-service`.

| Pattern | Labels | Outcome |
|---|---|---|
| `structured-logging` | 3 | One label per config file whose `logging.pattern.level` includes `%X{traceId}` and `%X{spanId}`: `api-gateway` `src/main/resources/application.properties` (line 54; Zipkin tracing configured at 49-50), `discovery-server` `src/main/resources/application.yaml` (43-44), `product-service` `src/main/resources/application.yaml` (31-33). |

- **Near-miss skipped** (no `is_tc: false` label, per "Patterns the repo doesn't have"):
  - `notification-service` `NotificationServiceApplication.java` lines 29-33: logs the trace ID inside one log
    message (`tracer.currentSpan().context().traceId()`), with no `MDC.put` and no logging pattern. Treated as the
    "`log.info(... id)` doesn't count" edge case.
- **Nothing else:** there are no logback or log4j files; no `MDC`, `LogstashEncoder` or `logging.structured`
  anywhere; and no trace-ID pattern in `admin-server`, `inventory-service` or `order-service`.
- **No rule run:** no rule, candidate or Claude output for this repo was looked at. Only `git grep` and file reads
  were used, with output kept out of the repo.
- **Pending:** the agreement sample (seed 2026); C is second labeller for A's patterns.

---

## 2026-12-06: distributed-transactions-kafka @ eac0785 (distributed-tracing, labeller D)

- **Repo:** `distributed-transactions-kafka` at `eac0785df5cc99122360fd45f7cd7b99581ac45b`, an added
  held-out repo (`role: test`).
- **Who:** labeller D (Karan), primary labeller for Person A's patterns, here `distributed-tracing` only,
  from GUIDELINES.md only. Done before looking at any rule, prompt or Claude output for this repo.
- **Scope:** `distributed-tracing` over all 4 modules found by the scanner: `common-lib`, `order-service`,
  `payment-service`, `stock-service`.

| Pattern | Labels | Outcome |
|---|---|---|
| `distributed-tracing` | 3 | `order-service`, `payment-service`, `stock-service`: each declares `spring-boot-starter-zipkin` and `spring-boot-micrometer-tracing-opentelemetry` (`build.gradle` lines 12-13) and enables `management.tracing` with a Zipkin endpoint in `application.yml`. `order-service` also creates manual spans with `Tracer` (`OrderGeneratorService.java` lines 63-67). Payment and stock enable observation on their Kafka listener factory and template. |

- **No label:** `common-lib`, a shared library (Avro and Lombok only), with no tracing dependency, config or code.
- **Outside any service (evidence only, can't be labelled):** the Zipkin server in `k8s/zipkin/zipkin.yml` and
  `kraft-kafka-schema-registry-ui.yml`, and `MANAGEMENT_ZIPKIN_TRACING_ENDPOINT` in `k8s/app/*-v1.yml`.
- **No rule run:** no rule, candidate or Claude output for this repo was looked at. Only the scanner, `git grep`
  and file reads were used, with output kept out of the repo.
- **Pending:** the agreement sample (seed 2026); C is second labeller for A's patterns.

---

## 2026-12-06: spring-kafka-microservices-app @ 5b747e4

- **Repo:** `spring-kafka-microservices-app` at `5b747e44ccc0992556e1e14432957a18514455fd`, an added
  held-out repo (`role: test`). It is labelled **only** for `structured-logging` and `circuit-breaker-retry`.
  Score it only on those patterns (`score.py --pattern`).
- **Who:** labeller B (Abhishek), primary labeller for Person C's patterns, from GUIDELINES.md only.
  No rule had been run on this repo.
- **Scope:** all 7 services: `admin-server`, `api-gateway`, `discovery-server`, `inventory-service`,
  `notification-service`, `order-service`, `product-service`.

| Pattern | Labels | Outcome |
|---|---|---|
| `circuit-breaker-retry` | 2 | Both in `order-service`, around its call to `inventory-service` (`OrderService.java` lines 63-68). `OrderController.java` lines 30-32: `@CircuitBreaker(name = "inventory", fallbackMethod = ...)`, `@TimeLimiter` and `@Retry` on `placeOrder`. `application.yaml` lines 50-73: the `resilience4j` block for the `inventory` instance (circuit breaker, time limiter, retry). |

- **Near-misses skipped:**
  - `admin-server` `pom.xml` lines 41-44: `spring-retry` dependency, with no `@EnableRetry`, `@Retryable` or
    `RetryTemplate` anywhere. An unused dependency.
  - `api-gateway` routes (`application.properties` lines 22-39): no `CircuitBreaker` or `Retry` filter.
  - `order-service` `fallbackMethod` (lines 40-42): covered by the breaker label.
  - `order-service` `management.health.circuitbreakers` (`application.yaml` lines 37-40): exposes the
    breaker's state, not part of the breaker.
- **Pending:** `structured-logging` (primary D). Then the agreement sample: A is second for `circuit-breaker-retry`.

---

## 2026-12-06: distributed-transactions-kafka @ eac0785

- **Repo:** `distributed-transactions-kafka` at `eac0785df5cc99122360fd45f7cd7b99581ac45b`, an added
  held-out repo (`role: test`). It is labelled **only** for `saga`, `event-schema-versioning`,
  `distributed-tracing` and `health-checks`. Score it only on those patterns (`score.py --pattern`).
- **Who:** labeller B (Abhishek), primary labeller for Person C's patterns (`saga`, `health-checks`), from
  GUIDELINES.md only. No rule had been run on this repo.
- **Scope:** all 4 modules: `common-lib`, `order-service`, `payment-service`, `stock-service`.

| Pattern | Labels | Outcome |
|---|---|---|
| `saga` | 1 | `order-service`, the service that starts the saga (choreography over Kafka). `OrderController.java` lines 32-38 and `OrderGeneratorService.java` line 71 publish `NEW` orders to `orders`. `payment-service` and `stock-service` reserve and reply on `orders.payment` / `orders.stock`. `order-service` joins the replies (`OrderServiceApplication.java` lines 88-100) and publishes `CONFIRMED`, `REJECT` or `ROLLBACK` (`OrderManagementService.java` lines 30-36). On `ROLLBACK`, the side that accepted undoes its reservation (`payment-service` `OrderManagementService.confirm()` lines 41-53, `stock-service` `OrderManageService.confirm()` lines 42-53). |
| `health-checks` | 3 | `order-service`, `payment-service`, `stock-service`: each declares `spring-boot-starter-actuator` (`build.gradle` line 9, 10, 10). |

- **Near-misses skipped:**
  - `saga`: `payment-service` and `stock-service` only react and compensate, so they get no label of their
    own (choreography edge case). One saga, one label.
  - `health-checks`: `common-lib` is a library with Avro schemas and constants, with no Spring Boot app or
    actuator. The Kubernetes manifests in `k8s/app/` (repo root) have no liveness or readiness probes.
- **Pending:** `distributed-tracing` (primary D). Then the agreement sample: A is second for `saga` and
  `health-checks`. `event-schema-versioning` (primary A) is in the entry below; its labels and these were
  combined in the same file when #63 merged, both kept.

---

## 2026-12-06: distributed-transactions-kafka @ eac0785

- **Repo:** `distributed-transactions-kafka` at `eac0785df5cc99122360fd45f7cd7b99581ac45b`
  (`github.com/ashutoshsahoo/distributed-transactions-kafka`), a held-out test repo.
  Pinned in `targets.yaml` on `main` since #62 (`role: test`).
- **Who:** labeller A (Vatsalya), primary labeller for Person B's patterns, here `event-schema-versioning`
  only, labelling from GUIDELINES.md only. Done before looking at any rule or Claude output.
- **Scope:** `event-schema-versioning` only, over all 4 services found by the scanner: `common-lib`,
  `order-service`, `payment-service`, `stock-service`. B's other patterns on this repo aren't covered here.

| Pattern | Labels | Outcome |
|---|---|---|
| `event-schema-versioning` | 2 | The two Avro schemas in `common-lib/src/main/avro/`: `Order.avsc`, the order event that is the value of every record on `orders`, `orders.payment` and `orders.stock`; and `OrderKey.avsc`, the record key (`orderId` only), labelled as unsure. All three services use them through Confluent's schema registry (`schema.registry.url`, `KafkaAvroSerializer`/`KafkaAvroDeserializer`, `SpecificAvroSerde`). Neither schema has field defaults or a version in its name or namespace, and no registry compatibility level is set. |

- **Near-misses skipped** (no `is_tc: false` labels, per "Patterns the repo doesn't have"): order-service
  `OrderDto.java`, an HTTP response body never sent to Kafka; the registry settings in the three services'
  `application.yml`; and the registry-backed serdes in order-service `OrderServiceApplication.java`. The last
  four are evidence for the two schemas, not schema files.
- **Schema registry server is outside any service:** it runs from the root `kraft-kafka-schema-registry-ui.yml`
  and `k8s/kafka/kafka-kraft-stack.yaml`, and `k8s/app/*-v1.yml` pass its URL to the services. Files outside
  any service can't be labelled (known limitation), so they are evidence only.
- **No rule run:** no rule, candidate or Claude output for this repo was looked at.
  Only the scanner was run, with output kept out of the repo.
- **Pending:**
  - **Second labeller:** D (Karan) for B's patterns. Draw the agreement sample (seed 2026) once these are frozen;
    D answers it without opening the label file first.
  - **Same file on another branch:** `origin/abhi/added-test-labels-c` also creates
    `ground_truth/distributed-transactions-kafka.json`. It wasn't opened here, because A is a blind second labeller
    for its patterns. The second of the two PRs to merge will conflict on that file, so someone who isn't labelling
    those patterns blind should combine them.

---

## 2026-12-06: cs6510-checkout-microservices @ 241caa7 (gateway DTO ruling)

- **Ruling (Abhi, owner of `immutable-data-contracts`):** the 5 gateway `dto/` files (`AnalyticsDtos`,
  `ApiError`, `CatalogDtos`, `InventoryDtos`, `TransactionDtos`) are **not counted**. They are HTTP bodies
  for the external load client and are never sent to another service. The guideline's "What it is" covers
  objects sent between services, and those are the 11 `contracts` records, already labelled.
  Recorded as an edge case in GUIDELINES.md, with a change-log row.
- **Label changes:** none. `immutable-data-contracts` stays at 11 labels.
- **Resolves:** the "Gateway DTO ruling" pending item in the 2026-12-01 entry below.
- **Next:** the held-out agreement sample (seed 2026) for B's and D's patterns.

---

## 2026-12-05: cs6510-checkout-microservices @ 241caa7

- **Repo:** `cs6510-checkout-microservices` at `241caa78568f1fb19056b85d318adfd07f8326b0`
  (path `week6-events`), the held-out test set.
- **Who:** labeller C (Neil), Job D: primary labeller for Person D's patterns, labelling from GUIDELINES.md only.
  Done before looking at any rule, prompt or Claude output for these patterns.
- **Scope:** all 8 services found by the scanner (listed in the 2026-11-27 entry below).

| Pattern | Labels | Outcome |
|---|---|---|
| `gateway` | 1 | `gateway`: the only service with a port and the only one the load client talks to (`application.properties` lines 2-5); its controllers forward requests to the other services as broker queries instead of the client calling them directly. No other service is an entry point. |
| `externalised-config` | 0 | No labels. Every service reads a local `application.properties`; there's no `spring.config.import`, config server, Consul, Vault or config map anywhere. |
| `feature-flags` | 0 | No labels. Near-misses skipped: `service-support` `EventJson` lines 20-21 (`.disable(...)` on Jackson serialization settings: hard-coded library settings, not an app feature switched without a code change), and the `@ConfigurationProperties` settings classes (timeouts, broker address: config, not on/off switches). |

- **No rule run:** no rule, prompt or Claude output for D's patterns was looked at. Only the scanner and
  `git grep` searches were run, with output kept out of the repo.
- **Consequence:** `abstraction` has 1 positive in the test set (`gateway`), so recall there rests on one label.
  `configurability` has none, so its recall can't be measured.
- **Pending:** the held-out agreement sample (seed 2026) can now be drawn for B's and D's patterns.

---

## 2026-12-01: cs6510-checkout-microservices @ 241caa7

- **Repo:** `cs6510-checkout-microservices` at `241caa78568f1fb19056b85d318adfd07f8326b0`
  (path `week6-events`), the held-out test set.
- **Who:** labeller A (Vatsalya), Job B: primary labeller for Person B's patterns, labelling from GUIDELINES.md only.
  Done before looking at any rule or Claude output.
- **Scope:** all 8 services found by the scanner in `week6-events` (listed in the 2026-11-27 entry below).

| Pattern | Labels | Outcome |
|---|---|---|
| `immutable-data-contracts` | 11 | One label per record file in `contracts` that is sent between services over the broker: the 5 events and commands (`CatalogItemPublished`, `TransactionStarted`, `ItemScanned`, `CheckoutRequested`, `CheckoutCompleted`) and the 6 query and reply records (`LowStockQuery`/`LowStockReport`, `PopularItemsQuery`/`PopularItemsReport`, `TransactionStatusQuery`/`TransactionStatus`). Four have a `List` field, so they are only shallowly immutable; each label's `notes` says so. The gateway's 5 `dto/` files are left out until Abhi rules on them (see Pending). |
| `versioned-api` | 0 | No labels. The only OpenAPI spec, `spec/self-checkout-openapi.yaml`, is at the repo root, outside `week6-events`, so it can't be labelled. There are no `.proto` files (week 6 has no gRPC). |
| `event-schema-versioning` | 0 | No labels. Events are plain JSON (`EventJson`: "JSON rather than protobuf"). There's no `.avsc`, `.proto` or AsyncAPI file, no schema registry, and no version in any event name, package or topic. |

- **Near-misses skipped** (no `is_tc: false` labels, per "Patterns the repo doesn't have"):
  - `versioned-api`: the 4 gateway controllers (unversioned paths, no spec file in `week6-events`).
  - `immutable-data-contracts`: `TopicSpec` (topic setup, not a message), the 5 `@ConfigurationProperties` records,
    the 11 records that stay inside one service (analytics pipeline and views, catalog `ItemView`,
    gateway `ItemSnapshot` and `BasketBook.ScanView`), and the 2 JPA entities.
  - `event-schema-versioning`: the 5 event and command records in `contracts`, sent as plain JSON,
    and `EventJson`, which ignores unknown fields but is not a schema.
- **No rule run:** no rule, candidate or Claude output for this repo was looked at, and there are no course-repo files
  in `results/` or on any branch. Only the scanner was run, with output kept out of the repo.
- **Consequence:** `versioned-api` and `event-schema-versioning` have no positive instances in the test set,
  so their recall can't be measured. The `week6-events` scope hides the repo's only API spec.
  With `saga` also at 0 (2026-11-30 entry), the `modularity` category has no positives at all.
- **Pending:**
  - **Gateway DTO ruling (Abhi):** the 5 gateway `dto/` files (`AnalyticsDtos`, `ApiError`, `CatalogDtos`,
    `InventoryDtos`, `TransactionDtos`) are HTTP bodies for the external load client only, not sent to another service.
    If they count, 5 `immutable-data-contracts` labels get added.
  - **Job B (D as second labeller):** once these labels are frozen, draw the 20% sample with seed 2026.
    D answers it without opening the label file first (GUIDELINES.md, "Agreement sample").
- **Label file:** `ground_truth/cs6510-checkout-microservices.json` now exists, holding B's patterns only.
  C's primary labels for D's patterns are still outstanding, so the test set isn't finished.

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
