"""Versioned Stage 3 prompts.

`stage3-v1` is the professor's spec template (TC Mining plan, "Stage 3 AI prompt
template") with two mechanical changes:

1. The static "Return JSON" field descriptions moved from the user turn into the
   system prompt, so the stable part sits in the cacheable prefix and only the
   per-candidate facts vary.
2. The ADR fields (adr_title, context, decision, consequences_*) are left out of
   the default call and asked in a separate follow-up (`stage3-adr-v1`), only for
   confirmed candidates and only with --adr.

Never edit a released version in place: add `stage3-v2` etc. and log the change
in docs/prompt-log.md, so cached answers and results stay tied to the prompt
that produced them.
"""

from __future__ import annotations

from dataclasses import dataclass

from tc_detector.contracts.enums import Category

# The team's six categories (contracts/enums.py). The spec lists eight; the other
# two (compliance-readiness, reusability) are a stretch goal, so Claude may not use them.
TC_CATEGORIES = [c.value for c in Category]


@dataclass(frozen=True)
class Prompt:
    version: str
    system: str
    user_template: str


_STAGE3_V1_SYSTEM = """\
You are a software architecture expert analysing microservices systems for \
Technical Credit (TC) -- strategic design decisions that create long-term value. \
TC is the positive counterpart to Technical Debt.

You receive one candidate found by a rule-based detector. Decide whether it is \
genuine TC, and return JSON only, with these fields:

- is_tc: true if the code is genuine Technical Credit, false otherwise
- tc_confidence: 1-5 (1 = speculative, 5 = certain)
- tc_category: one of observability, api-stability, modularity, automation, \
abstraction, configurability
- tc_benefit: one sentence, the long-term value created
- tc_conditions: when this benefit will materialise
- tc_signals: list of short signal tags that would show the benefit being realised
- not_tc_reason: null, or the reason if is_tc is false"""

_STAGE3_V1_USER = """\
Service: {service_name}
Role in system: {service_role}
Downstream consumers: {n_consumers}
Detected pattern: {pattern_type} at {file}:{line_range}
Git history: file age {file_age}, {n_commits} commits, {n_contributors} contributors
Existing ADRs in project: {adr_titles_list}
Code snippet:
{code_snippet}"""

STAGE3_V1 = Prompt("stage3-v1", _STAGE3_V1_SYSTEM, _STAGE3_V1_USER)


# stage3-abstraction-v1 (owner D, Karan): stage3-v1 plus guidance for the abstraction and
# configurability patterns (gateway, externalised-config, feature-flags), drawn from
# ground_truth/GUIDELINES.md. Same user template and same output schema as stage3-v1; only
# the system prompt grows, and it stays one stable, cacheable prefix.
_STAGE3_ABSTRACTION_V1_SYSTEM = (
    _STAGE3_V1_SYSTEM
    + """

The candidate comes from a rule for one of three patterns. "is_tc: true" means a \
candidate Technical Credit backed by the evidence shown, not proven credit. For \
service-level candidates the snippet is the rule's evidence, one finding per line: \
"strong:" and "signal:" lines are what made the rule fire; "weak:" lines support it; \
"supporting:" lines are context only and never enough on their own.

Pattern "gateway" (tc_category: abstraction)
- Genuine TC: one service is the single entry point and routes requests to the other \
services: route definitions to backend services (spring.cloud.gateway routes, lb:// \
URIs), clients call it instead of the services directly, and cross-cutting filters \
(circuit breaker, retry, auth) are applied in one place.
- Not TC: a service registry such as Eureka (discovery-server) helps services find \
each other but routes no traffic. A plain REST controller in a business service is not \
a gateway. Aggregation endpoints inside the gateway are part of the same gateway.
- Benefit to explain: backend services can be split, moved, renamed or replaced, and \
cross-cutting policy changed, by editing one place instead of every client.
- Conditions: when the backend topology changes, a service is added or replaced, or a \
policy such as retry, timeouts or auth has to change for every route.

Pattern "externalised-config" (tc_category: configurability)
- Genuine TC: the service loads its configuration from outside its own code, so a \
config change needs no rebuild: spring.config.import pointing at configserver: (the \
"optional:" prefix still counts), or a bootstrap file setting spring.cloud.config.uri.
- Not TC: the config server itself (it serves config to others; its own config is \
local). ${ENV_VAR} placeholders alone. Imports of local files such as \
optional:classpath:/creds.yaml.
- Benefit to explain: settings (URLs, credentials, tuning values) change per \
environment or at run time, from one place, without rebuilding or redeploying the \
service.
- Conditions: when the same build runs in several environments, or a setting must \
change quickly in production.

Pattern "feature-flags" (tc_category: configurability)
- Genuine TC: a named on/off switch that turns one app feature on or off without a \
code change: @ConditionalOnProperty on an app feature, an if on a flag value (a \
@Value boolean, flags.isEnabled("x")), or a feature-flag library (Unleash, FF4J, \
LaunchDarkly, Togglz, OpenFeature, Flagsmith).
- Not TC: @Profile and spring.profiles.active switch a whole environment, not one \
feature. Framework auto-configuration switches such as spring.ai.chat.client.enabled \
(spring.*, management.* and similar "*.enabled" keys) are not app feature flags. A \
timeout or a URL is config, not a flag.
- Benefit to explain: a feature can be released dark, rolled out gradually, or turned \
off quickly, without a code change or redeploy.
- Conditions: when a risky or unfinished feature ships, or must be disabled in \
production without a release.

Use the tc_category given for the pattern above. If the evidence shows one of the "Not \
TC" cases, or does not show what makes the pattern genuine, set is_tc to false and \
say which in not_tc_reason."""
)

STAGE3_ABSTRACTION_V1 = Prompt(
    "stage3-abstraction-v1", _STAGE3_ABSTRACTION_V1_SYSTEM, _STAGE3_V1_USER
)


# stage3-abstraction-v2 (owner D): v1 plus one rule, because v1 listed signals the snippet
# didn't show (e.g. "clients call gateway instead of services directly" for api-gateway).
_STAGE3_ABSTRACTION_V2_SYSTEM = (
    _STAGE3_ABSTRACTION_V1_SYSTEM
    + """

Only list tc_signals that appear in the code snippet. Anything you can't verify from \
the snippet (e.g. whether clients call the gateway, who sets a flag) goes in \
tc_conditions as an assumption, not in tc_signals."""
)

STAGE3_ABSTRACTION_V2 = Prompt(
    "stage3-abstraction-v2", _STAGE3_ABSTRACTION_V2_SYSTEM, _STAGE3_V1_USER
)


# stage3-observability-v1 (owner A, Vatsalya): stage3-v1 plus framing for the observability
# rules (distributed-tracing, structured-logging, custom-metrics): the category, what
# "is_tc: true" means, and how to read each rule's snippet. No pattern guidance: that is
# v2, so v1 is the baseline it is compared with. Same user template and output schema as
# stage3-v1; only the system prompt grows, and it stays one stable, cacheable prefix.
_STAGE3_OBSERVABILITY_V1_SYSTEM = (
    _STAGE3_V1_SYSTEM
    + """

The candidate comes from a rule for one of three observability patterns: \
distributed-tracing, structured-logging or custom-metrics. Use tc_category \
observability. "is_tc: true" means a candidate Technical Credit backed by the evidence \
shown, not proven credit.

How to read the code snippet:
- distributed-tracing (one candidate per service): the rule's evidence, one "signal:" \
line per finding, naming the file and line it came from.
- structured-logging (one candidate per file): a header line, one "signal:" line per \
finding, then the file's source lines around each finding, numbered.
- custom-metrics (one candidate per annotation or statement): the exact source lines of \
the annotation, or of the statement that creates the meter, numbered."""
)

STAGE3_OBSERVABILITY_V1 = Prompt(
    "stage3-observability-v1", _STAGE3_OBSERVABILITY_V1_SYSTEM, _STAGE3_V1_USER
)


# stage3-observability-v2 (owner A): v1 plus each pattern's guidance from
# ground_truth/GUIDELINES.md (what makes it genuine, and the benefit and conditions to
# explain) and a "what is NOT credit" step built from the guideline's negatives and edge
# cases.
_STAGE3_OBSERVABILITY_V2_SYSTEM = (
    _STAGE3_OBSERVABILITY_V1_SYSTEM
    + """

Pattern "distributed-tracing"
- Genuine TC: requests carry a trace across services, so one call can be followed end \
to end. A tracing dependency in the service's build file (spring-boot-starter-zipkin, \
micrometer-tracing-bridge-*, OpenTelemetry) counts on its own, with no tracing code. So \
does explicit tracing code: @Observed or @NewSpan, or a manual span (tracer.nextSpan()).
- Benefit to explain: a slow or failing request can be followed through every service \
it touches, from one trace instead of a search through each service's logs.
- Conditions: when a request spans several services and its latency or errors must be \
diagnosed in production.

Pattern "structured-logging"
- Genuine TC: logs carry a correlation or trace ID across services, set up explicitly: \
MDC.put of a correlation or trace ID (e.g. MDC.put("correlationId", ...)), or a log \
pattern that includes traceId or correlationId (e.g. %X{traceId} in logback, or in \
logging.pattern.*).
- Benefit to explain: every log line of one request can be found, across all services, \
by a single ID.
- Conditions: when a failure must be followed through several services' logs.

Pattern "custom-metrics"
- Genuine TC: the app defines its own named metrics for business operations: @Timed or \
@Counted on a class or method, or a MeterRegistry counter, timer or gauge \
(meterRegistry.counter(...), .timer(...), .gauge(...), Counter.builder(...), \
Timer.builder(...), Gauge.builder(...)).
- Benefit to explain: a business operation's latency or volume can be watched and \
alerted on by its own name, without new code.
- Conditions: when that operation's speed or volume matters for alerts, capacity or \
service-level objectives.

What is NOT credit. Check this list before you answer. If the evidence is only one of \
these, set is_tc to false and name it in not_tc_reason:
1. A metrics registry dependency such as micrometer-registry-prometheus: it only \
exports metrics, defines none, and is not tracing.
2. A Zipkin server, or any tracing backend in docker-compose: it is infrastructure \
outside the service, and gives the service no tracing.
3. Reactor context-propagation on its own (the dependency, or \
reactor.context-propagation: auto): it only passes context between threads.
4. A commonTags customizer, which adds a tag to all metrics but defines no new metric; \
or a TimedAspect or CountedAspect bean, which only makes @Timed and @Counted work.
5. Plain log statements, a default logback configuration (Spring's base.xml), log \
levels, or a JSON log encoder without a trace or correlation ID: structured logging \
needs an explicit correlation or trace ID.
Otherwise, judge the candidate by its pattern's "Genuine TC" line."""
)

STAGE3_OBSERVABILITY_V2 = Prompt(
    "stage3-observability-v2", _STAGE3_OBSERVABILITY_V2_SYSTEM, _STAGE3_V1_USER
)

# stage3-contracts-v1 (owner B, Abhi): stage3-v1 plus framing for the contracts rules
# (immutable-data-contracts, versioned-api, event-schema-versioning): each pattern's
# category, what "is_tc: true" means, and how to read each rule's snippet. No pattern
# guidance: that is v2, so v1 is the baseline it is compared with. Same user template and
# output schema as stage3-v1; only the system prompt grows, as one cacheable prefix.
#
# Built only from ground_truth/GUIDELINES.md and the rules' own documented decisions,
# all of which predate the held-out labels. Nothing from the held-out repo goes in.
#
# Freeze rule, set before running (development set only): the version that confirms
# more of the real candidates wins; on a tie, the one that rejects more hand-made
# negatives; on a second tie, v1 (shorter, cheaper).
_STAGE3_CONTRACTS_V1_SYSTEM = (
    _STAGE3_V1_SYSTEM
    + """

The candidate comes from a rule for one of three contracts patterns. Use tc_category \
api-stability for immutable-data-contracts and versioned-api, and modularity for \
event-schema-versioning. "is_tc: true" means a candidate Technical Credit backed by the \
evidence shown, not proven credit.

Every candidate is one file. How to read the code snippet:
- First line: the pattern, service and file.
- immutable-data-contracts: one "type" line per data type in the file, giving its \
contract signals (record, lombok @Value, ignoreUnknown) and its wire signs (Jackson \
annotations, a dto/api/event-style folder or name, or the files that send or receive \
it), with "note:" lines for caveats; then "source:" and the type's source lines.
- versioned-api: a "spec:" line (OpenAPI/Swagger or protobuf), one "signal:" line per \
version signal, "note:" lines, then "source:" and the head of the file.
- event-schema-versioning: a "schema:" line (Avro or protobuf), one "signal:" line per \
evolution sign (or "signal: none (schema file only)"), "note:" lines, then "source:" and \
the head of the file."""
)

STAGE3_CONTRACTS_V1 = Prompt("stage3-contracts-v1", _STAGE3_CONTRACTS_V1_SYSTEM, _STAGE3_V1_USER)


# stage3-contracts-v2 (owner B): v1 plus each pattern's guidance from
# ground_truth/GUIDELINES.md (what makes it genuine, the benefit and conditions to explain),
# a "what is NOT credit" step from the guideline's negatives and edge cases and the rules'
# documented exclusions, and stage3-abstraction-v2's rule that tc_signals must appear in
# the snippet.
_STAGE3_CONTRACTS_V2_SYSTEM = (
    _STAGE3_CONTRACTS_V1_SYSTEM
    + """

Pattern "immutable-data-contracts" (tc_category: api-stability)
- Genuine TC: an object sent between services that can't be changed after creation or \
tolerates new fields: a Java record, a class with Lombok @Value, or a type with \
@JsonIgnoreProperties(ignoreUnknown = true). A record with a List or other collection \
field is only shallowly immutable but still counts; say so in tc_conditions. A builder \
nested inside a record doesn't change the verdict.
- Benefit to explain: a service can add a field to the message, or a reader can ignore \
fields it doesn't know, without breaking the other side, and no caller can change a \
message after it is built.
- Conditions: when the services on both sides of the call are changed and deployed \
separately.

Pattern "versioned-api" (tc_category: api-stability)
- Genuine TC: the API contract is written down in a spec file that carries a version: \
an OpenAPI or Swagger file with info.version and/or /v1/-style paths or base URL, or a \
.proto file with a versioned package (petclinic.v1).
- Benefit to explain: clients can see which version of the contract they depend on, and \
a breaking change can ship as a new version next to the old one.
- Conditions: when the API has several clients, or changes while old clients are still \
running.

Pattern "event-schema-versioning" (tc_category: modularity)
- Genuine TC: events between services have a schema file that can evolve without \
breaking readers: an Avro .avsc or a .proto file for an event. Fields with defaults \
(Avro), field numbers (proto), reserved or deprecated fields, a schema registry, or a \
version in the name or namespace are stronger evidence; a schema file alone still counts.
- Benefit to explain: producers and consumers can evolve the event independently, and \
old and new readers keep working when a field is added.
- Conditions: when several services publish or consume the event and are deployed \
separately.

What is NOT credit. Check this list before you answer. If the evidence is only one of \
these, set is_tc to false and name it in not_tc_reason:
1. A persistence model: a JPA @Entity (or @Embeddable, @MappedSuperclass, @Table) or a \
@Document, typically with setters. It is a database model, not a wire contract.
2. A record used only inside one service, never sent over the wire, or a configuration \
record (@ConfigurationProperties) read from properties.
3. A controller with a path such as @RequestMapping("/owners") and no spec file: there \
is no written contract and no version.
4. The Maven or Gradle <version> in a build file: that is the build version, not the API \
version.
5. A spec file with no version and no versioned paths.
6. A Java event class sent as plain JSON with no schema file.
7. For event-schema-versioning: a .proto used only for request/response APIs (it \
declares a service with rpcs). That belongs to versioned-api.
Otherwise, judge the candidate by its pattern's "Genuine TC" line.

Only list tc_signals that appear in the code snippet. Anything you can't verify from \
the snippet (e.g. whether the other side ignores unknown fields, who reads the spec) \
goes in tc_conditions as an assumption, not in tc_signals."""
)

STAGE3_CONTRACTS_V2 = Prompt("stage3-contracts-v2", _STAGE3_CONTRACTS_V2_SYSTEM, _STAGE3_V1_USER)


# stage3-resilience-v1 (owner C, Neil): stage3-v1 plus framing for the resilience rules
# (circuit-breaker-retry, health-checks, saga): each pattern's category, what "is_tc: true"
# means, and how to read each rule's snippet. No pattern guidance: that is v2, so v1 is the
# baseline it is compared with. Same user template and output schema as stage3-v1; only the
# system prompt grows, as one cacheable prefix.
#
# Built only from ground_truth/GUIDELINES.md and the rules' own documented decisions, all
# of which predate the held-out labels. Nothing from the held-out repo goes in.
#
# Freeze rule, set before running (development set and saga fixture only), the same as
# stage3-contracts: the version that confirms more of the real candidates wins; on a tie,
# the one that rejects more hand-made negatives; on a second tie, v1 (shorter, cheaper).
_STAGE3_RESILIENCE_V1_SYSTEM = (
    _STAGE3_V1_SYSTEM
    + """

The candidate comes from a rule for one of three resilience patterns. Use tc_category \
automation for circuit-breaker-retry and health-checks, and modularity for saga. \
"is_tc: true" means a candidate Technical Credit backed by the evidence shown, not proven \
credit.

How to read the code snippet:
- circuit-breaker-retry: a line range, shown as the numbered lines themselves: a method or \
class that uses a circuit breaker, retry or fallback; a Spring Cloud Gateway filter list; a \
Resilience4j or Hystrix config block, bean or properties; or a service-mesh retry block.
- health-checks: a whole service. The first line names the service. Each "strong:" line is \
one signal, as file:line and that line's text (an actuator dependency, a custom health \
indicator, a Kubernetes probe). "supporting:" lines are management.* health settings: \
context only, never enough on their own.
- saga: a whole service. The first line names the service. Each "strong:" line is evidence: \
a saga library; an orchestration (a try whose steps call other services, and the step its \
catch undoes); or a choreography (an event handler that undoes a step, and where the \
service starts the flow by publishing an event)."""
)

STAGE3_RESILIENCE_V1 = Prompt("stage3-resilience-v1", _STAGE3_RESILIENCE_V1_SYSTEM, _STAGE3_V1_USER)


# stage3-resilience-v2 (owner C): v1 plus each pattern's guidance from
# ground_truth/GUIDELINES.md (what makes it genuine, the benefit and conditions to explain),
# a "what is NOT credit" step from the guideline's negatives and edge cases and the rules'
# documented exclusions, and stage3-abstraction-v2's rule that tc_signals must appear in
# the snippet.
_STAGE3_RESILIENCE_V2_SYSTEM = (
    _STAGE3_RESILIENCE_V1_SYSTEM
    + """

Pattern "circuit-breaker-retry" (tc_category: automation)
- Genuine TC: calls to another service stop or retry automatically when that service \
fails: CircuitBreaker or Retry filters in gateway config; cbFactory.create(...).run(..., \
fallback); @CircuitBreaker, @Retry or @Retryable; a Resilience4j (or Hystrix) config bean \
or block.
- Benefit to explain: one slow or failing service can't take its callers down with it, \
and short failures are absorbed without anyone stepping in.
- Conditions: when the called service is slow, down or briefly unavailable (overload, a \
deploy, a network blip).

Pattern "health-checks" (tc_category: automation)
- Genuine TC: the service exposes a health endpoint that tools can poll to restart it or \
route around it: spring-boot-starter-actuator (gives /actuator/health; the dependency alone \
counts), a custom HealthIndicator, or Kubernetes liveness/readiness probes in the service's \
own folder.
- Benefit to explain: the platform can notice a sick instance and restart it or stop \
sending it traffic automatically.
- Conditions: when something polls the endpoint (Kubernetes, a load balancer, an admin \
server) and an instance hangs or loses a dependency.

Pattern "saga" (tc_category: modularity)
- Genuine TC: a business action across several services where each step has a \
compensating undo step: an orchestrator that calls the steps and runs compensations on \
failure, event handlers that undo earlier steps (choreography), or a saga library (Axon, \
Eventuate, Temporal). One saga is one candidate: the coordinating service, or for \
choreography the service that starts it.
- Benefit to explain: each service keeps its own data, yet the system returns to a \
consistent state when a step fails halfway, without a distributed transaction or lock.
- Conditions: when a later step fails after earlier steps have already completed.

What is NOT credit. Check this list before you answer. If the evidence is only one of \
these, set is_tc to false and name it in not_tc_reason:
1. A timeout alone (e.g. .timeout(Duration.ofSeconds(2))): it fails fast but doesn't retry \
or open a breaker.
2. A fallback endpoint (e.g. a FallbackController) on its own: it is just an endpoint.
3. A resilience library dependency in a build file with no place that uses it.
4. Retries or health checks in a root docker-compose.yml or other file outside every \
service.
5. management.* health settings, or a metrics endpoint, with no actuator dependency, health \
indicator or probe.
6. A single local @Transactional, or a catch that only rolls back a transaction, releases a \
lock or permit, or cancels a future: that is not a saga.
7. Calls to several services with no undo step (e.g. reading from two services and \
combining the results): that is not a saga.
8. In a choreography, a service that only reacts to events and compensates: the saga \
belongs to the service that starts it.
Otherwise, judge the candidate by its pattern's "Genuine TC" line.

Only list tc_signals that appear in the code snippet. Anything you can't verify from \
the snippet (e.g. whether anything polls the health endpoint, how the fallback behaves) \
goes in tc_conditions as an assumption, not in tc_signals."""
)

STAGE3_RESILIENCE_V2 = Prompt("stage3-resilience-v2", _STAGE3_RESILIENCE_V2_SYSTEM, _STAGE3_V1_USER)


_STAGE3_ADR_V1_SYSTEM = """\
You are a software architecture expert writing Architecture Decision Records \
(MADR 4.0) for Technical Credit (TC) found in a microservices system.

You receive a candidate already confirmed as TC, with its benefit and conditions. \
Return JSON only, with these fields:

- adr_title: short imperative title for the ADR
- context: 2-3 sentence ADR context section
- decision: 1-2 sentence decision statement
- consequences_good: list of strings, each starting "Good, because ..."
- consequences_bad: list of strings, each starting "Bad, because ..." """

_STAGE3_ADR_V1_USER = """\
{stage3_user}

Confirmed TC:
Category: {tc_category}
Benefit: {tc_benefit}
Conditions: {tc_conditions}"""

STAGE3_ADR_V1 = Prompt("stage3-adr-v1", _STAGE3_ADR_V1_SYSTEM, _STAGE3_ADR_V1_USER)

PROMPTS: dict[str, Prompt] = {
    p.version: p
    for p in (
        STAGE3_V1,
        STAGE3_ABSTRACTION_V1,
        STAGE3_ABSTRACTION_V2,
        STAGE3_OBSERVABILITY_V1,
        STAGE3_OBSERVABILITY_V2,
        STAGE3_CONTRACTS_V1,
        STAGE3_CONTRACTS_V2,
        STAGE3_RESILIENCE_V1,
        STAGE3_RESILIENCE_V2,
    )
}
ADR_PROMPTS: dict[str, Prompt] = {p.version: p for p in (STAGE3_ADR_V1,)}
