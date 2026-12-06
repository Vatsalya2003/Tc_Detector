# Resilience patterns (owner: Neil, C)

## In one sentence each

- **Circuit breaker and retry** (`circuit-breaker-retry`, automation): a service wraps
  its calls to another service so that failed calls are retried a few times and,
  if that service keeps failing, calls stop and a fallback answer is served
  instead, which means one slow or broken service can't take its callers down
  with it, and the credit pays off whenever that dependency goes down.
- **Health checks** (`health-checks`, automation): each service reports whether
  it is alive and ready for traffic, so the platform can restart it or route
  around it automatically, and the credit pays off at every crash and every
  rolling deploy that needs no human.
- **Saga** (`saga`, modularity): a transaction that spans several services runs
  as a chain of local steps, each with an "undo" step, so every service keeps its
  own database yet the system still ends up consistent when a step fails halfway,
  and the credit pays off when you add a step or split a service without a
  distributed lock.

Where they occur in PetClinic (dev set, labelled by Abhi before Nov 20):
`circuit-breaker-retry` 4, all in `api-gateway` (the default `CircuitBreaker` + `Retry`
filters, the genai route breaker, the default Resilience4j config bean, and the programmatic
breaker in `ApiGatewayController`); `health-checks` 5 (every service with
`spring-boot-starter-actuator`); `saga` none.

## Settled with the labelling guidelines

1. **Circuit breaker unit:** `line_range` covering the whole filter or config block, or
   the lines from `create` to `run` (GUIDELINES.md). The rule emits one candidate per
   method (Java) or per filter list or config block (YAML), and merges adjacent
   `circuitbreaker:` and `retry:` blocks into one.
2. **A resilience dependency in `pom.xml` with no use site doesn't count.** PetClinic's
   `genai-service` has one and has no label.
3. **Health checks:** the actuator dependency alone counts (GUIDELINES.md).

## Rules

Run all three with `tc-rules-resilience --repo <target folder>` (`--pattern` to pick one). The
repo name and commit come from targets.yaml; a `role: test` target also needs `--held-out`.

| Pattern | Module | Unit | PetClinic (dev) |
|---|---|---|---|
| `circuit-breaker-retry` | `rules/resilience/circuit_breaker.py` | `line_range` | 4/4 found, 0 false positives |
| `health-checks` | `rules/resilience/health_checks.py` | `service` | 5/5 found, 0 false positives |
| `saga` | `rules/resilience/saga.py` | `service` | no instances, and 0 candidates; fixture 3/3, 0 false positives |

`health-checks` (`automation-health-checks-01`): one candidate per service with
`spring-boot-starter-actuator` in its own build file, a custom actuator health indicator
(class or `@Bean`), or a Kubernetes probe in a YAML file inside the service folder. The
snippet lists every signal as `strong:`, plus `management.*` health settings as
`supporting:`, which never count alone. Not detected: health checks outside every service
(e.g. a root `docker-compose.yml`), and actuator inherited only from a parent pom.

`saga` (`modularity-saga-{library,orchestration,choreography}-01`): one candidate per
service that coordinates or starts a saga. Library: Axon, Eventuate Tram or Temporal
sagas. Orchestration: a `try` with at least two steps, one of them another service, whose
`catch` undoes a step. Choreography: a compensating listener for a failure event in a
service that also publishes events from an entry point (it starts flows); services that
only react get none, even when they publish through a helper or a separate publisher class
that only their listeners call (callers are traced across the service's files). Not
detected: reactive `onErrorResume` compensation, functional Stream consumers,
LRA/Camel/Seata. Neither PetClinic nor the course repo has a saga. On the dev side it is
checked on the synthetic fixture `tests/fixtures/saga_repo` (owner-written labels: report
separately, not as accuracy). The held-out set has real saga labels on the added repo
`distributed-transactions-kafka` (labelled by Abhi), which is where its test accuracy comes from.

The dev scores are optimistic: the rules and the labels follow the same guideline.
