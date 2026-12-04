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

Where these patterns occur in PetClinic is deliberately not written here: Abhi
labels them, and must do so from the guidelines alone. Owner notes on the
development set are added after labels freeze on Nov 20.

## Questions for the labelling guidelines (Karan, S6)

1. Circuit breaker unit: I emit one candidate per **method** (Java) or per
   **filter list / config block** (YAML). The guideline should say the same, or
   one-to-one matching will count the extra granularity as false positives.
2. Do adjacent `circuitbreaker:` and `retry:` blocks under `resilience4j:` form
   one unit or two? The rule currently merges adjacent blocks into one.
3. Does a dependency in `pom.xml` with no use site count? The rule says no.
4. Health checks: is a default Actuator `/health` with no custom indicator TC,
   or only non-trivial checks (the spec says "non-trivial logic")?
   **Answered in GUIDELINES.md:** the actuator dependency alone counts.

## Rules

Run both with `tc-rules-resilience --repo <target folder>` (`--pattern` to pick one). The
repo name and commit come from targets.yaml.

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
that only their listeners call (callers are traced across the service's files). Not detected: reactive `onErrorResume` compensation, functional
Stream consumers, LRA/Camel/Seata. Neither PetClinic nor the course repo has a saga, so it
is checked on the synthetic fixture `tests/fixtures/saga_repo` (owner-written labels:
report separately, not as accuracy).

The dev scores are optimistic: the rules and the labels follow the same guideline.
