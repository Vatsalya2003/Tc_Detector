# Can a Rulebook and an LLM Find the Good Decisions in Your Codebase?

## We built a detector for "technical credit" in Java microservices, scored it against human labels, and spent about a dollar on Claude finding out where it works and where it doesn't.

*Karan Sanghvi, Neil Pandit, Vatsalya Dabhi and Abhishek Amkamgari*

---

## Introduction: the debt everyone measures, and the credit nobody does

Every engineering team knows the phrase *technical debt*: the shortcut that makes the next change slower. There are whole tool categories for finding it.

Its opposite gets far less attention. **Technical credit** is a design decision that makes a future change *cheaper*. A classic example: four services each call an email vendor directly. When you switch vendors, you edit four services. Put one gateway in front of the vendor and the same switch touches one place. The gateway was an investment, and the vendor switch is when it pays out.

That "when" matters. Credit only pays off if the change it prepares for actually happens, so no tool can *prove* a decision is credit. What a tool can do is point at the places where credit was built, with the evidence for each, so a person can decide. That was our goal: **find technical credit candidates in Java microservice repositories, with evidence, accurately and cheaply.**

We tested two ideas against each other. One is classic static analysis: hand-written rules that look for specific code shapes. The other is a large language model (Claude) reading the code. We wanted to know whether the LLM adds anything on top of rules, whether it could replace them, and what it costs.

**The short answer:** cheaply, yes. Accurately, *only where a rule fits how the code is written*. The rest of this article is how we got there.

---

## Research method

### Twelve patterns, four owners

We started from twelve technical credit patterns in six categories, three per team member:

- Observability: distributed tracing, structured (correlation-ID) logging, custom metrics
- API stability and modularity: immutable data contracts, versioned APIs, versioned event schemas
- Resilience: circuit breakers and retries, health checks, sagas
- Abstraction and configurability: an API gateway, externalised configuration, feature flags

Each owner wrote the detection rules for their own patterns.

### Ground truth, labelled before any rule ran

A detector's accuracy only means something against an answer key it didn't help write. So before any rule was run on a repository, people read the code and labelled every instance of every pattern by hand, following a shared guideline. The guideline defines each pattern and says what counts, what doesn't, and the edge cases.

Two rules kept the labels honest:

- Nobody labels their own patterns: We used a ring: each person's patterns were labelled by a teammate, a second teammate re-labelled a random 20% sample blind, and a third settled any disagreement.
- Every ruling is written down: When a hard case came up (are DTOs that only an outside client sees "contracts"?), the decision went into the guideline's change log, so the next labeller applies the same rule.

### A development set and a held-out test set

We tuned rules and prompts freely on a **development set**: Spring PetClinic Microservices (8 services, 42 labels), plus a second dev repository with Avro schemas and OpenAPI specs that PetClinic lacks.

The real test was a **held-out set**, scored exactly once, after every rule and prompt was frozen, and never tuned on. It started as one course repository, but that turned out to contain positives for only 2 of the 12 patterns. So we added three small open-source repositories, each labelled only for the patterns it was chosen to cover. In total that's 32 held-out labels across four repositories.

One repository we planned to add, Piggy Metrics, had to be dropped. One of us had already run our rules on it while evaluating it, so it was no longer "unseen". A test set is only a test set if nobody has looked at the detector's answers on it.

### Five experiments

1. **Rules only vs. rules + Claude:** does Claude improve on the rules?
2. **Everything to Claude:** could Claude replace the rules entirely?
3. **Small vs. mid-size model:** Claude Haiku vs. Claude Sonnet.
4. **Caching:** what does re-running cost?
5. **Consistency:** does the same question get the same answer five times?

We scored every run with precision (how many findings were real) and recall (how many real instances were found).

---

## Pipeline design

The detector is a five-stage pipeline. Each stage hands the next one a single, shared data format.

```
Scan  ──►  Rules  ──►  Claude  ──►  Evaluate  ──►  Report
inventory   candidates   verdicts    precision/     accuracy +
of services  + evidence  + reasons   recall vs.     dollars
and files                            human labels   per repo
```

### Stage 1: Scan

The scanner builds an inventory of the repository. A service is any folder with a `pom.xml` or `build.gradle`. Its name comes from `spring.application.name`, falling back to the folder name, which are the same names the labels use. Its files are sorted into groups (build, config, logging, Java, API specs, schemas), so each rule only reads what's relevant to it.

### Stage 2: Rules, and what one looks like

This stage uses no AI. Rules read build files and configuration directly, and parse Java with tree-sitter. Every rule emits the same **candidate** format: where the pattern is, at the right *unit*, and the evidence. The unit is a whole service, one file, or a range of lines, depending on the pattern.

Here is the core of the health-check rule. A service gets a candidate if its own build file has Spring Boot Actuator, if it defines a custom health indicator, or if a Kubernetes probe sits inside its folder:

```python
_ACTUATOR = re.compile(r"\bspring-boot-starter-actuator\b")
_PROBE = re.compile(r"^\s*(livenessProbe|readinessProbe|startupProbe)\s*:", re.MULTILINE)
# plus: a class implementing actuator's HealthIndicator, checked via its import
```

On PetClinic's API gateway, it emits this candidate:

```json
{
  "id": "spring-petclinic-microservices:api-gateway:-:service:health-checks",
  "unit": "service",
  "pattern": "health-checks",
  "category": "automation",
  "rule_id": "automation-health-checks-01",
  "snippet": "health-checks candidate: service api-gateway\nstrong: pom.xml:44: <artifactId>spring-boot-starter-actuator</artifactId>"
}
```

Other rules follow the same shape at different sizes:

- The contracts rule needs an immutable type (a Java record, for example) *plus* a sign that it crosses the wire: a Jackson annotation, a `dto` or `web` folder, a name ending in `Request` or `Event`, or use in a controller or HTTP or Kafka client of the same service.
- The saga rule parses `try`/`catch` blocks to find a step on another service that gets undone when a later step fails.

Because the format was frozen early, four people could build rules in parallel, and every rule's output flows through the later stages unchanged.

### Stage 3: Claude confirms or rejects, with reasons

This is the only stage that calls a model. For each candidate, Claude gets the snippet and a prompt for that pattern's area. It answers in a fixed JSON shape, enforced as structured output. For the gateway candidate above, it returned:

```json
{
  "is_tc": true,
  "tc_confidence": 4,
  "tc_category": "automation",
  "tc_benefit": "The api-gateway exposes a standard /actuator/health endpoint that platform tooling can poll to restart or route around a sick instance without manual intervention.",
  "tc_conditions": "Assumes something (Kubernetes, a load balancer, or an admin server) actually polls /actuator/health...",
  "tc_signals": ["spring-boot-starter-actuator dependency in pom.xml:44"],
  "not_tc_reason": null
}
```

Three design choices matter here.

- One frozen prompt per area: Each area wrote two prompt versions and compared them on the dev set only, with a rule for choosing the winner fixed *before* running. The winning version teaches the guideline's "doesn't count" cases explicitly. For example, the resilience prompt's first "not credit" item is *"A timeout alone: it fails fast but doesn't retry or open a breaker."* Given a hand-made wrong candidate that was only a timeout, Claude answered: *"Only a timeout(Duration.ofSeconds(2)) is applied; it fails fast but does not retry, open a circuit breaker, or invoke a fallback, which is listed as not credit."*
- Confidence is self-reported: `tc_confidence` (1 to 5) is Claude's own rating, returned in the same JSON. We never calibrated it, so we treat it as a hint, not a probability.
- Two caches: Our own response cache stores every answer under a key made of the prompt, the model and the settings, so an identical request costs nothing. Separately, Anthropic's prompt caching reuses the long, shared system prompt across calls, which roughly halves the cost of first runs. Every call is logged with its tokens and dollars, and those logs feed the cost report.

### Stages 4 and 5: Evaluate and report

The evaluator pairs each candidate with at most one human label at the same unit (service, file or overlapping lines), then computes precision and recall per pattern and per category. A pattern with no labels in a repository is reported as unscored, not as zero. The report puts accuracy next to the dollars spent, per repository.

---

## Results

### On the dev set, the rules were nearly perfect, and Claude mostly agreed

Rules alone found **41 of the 41** labelled instances on PetClinic, with one false find: **0.98 precision, 1.00 recall.** That's expected, because the rules were tuned there.

Adding Claude (Haiku) changed little:

```
PetClinic          rules only    rules + Claude (Haiku)
abstraction        1.00 / 1.00   1.00 / 1.00
observability      1.00 / 1.00   1.00 / 1.00
contracts          0.94 / 1.00   0.93 / 0.81
resilience         1.00 / 1.00   1.00 / 1.00
(precision / recall)
```

Claude kept the one false find, and on contracts it rejected three real but borderline data classes. Where it earned its place was on **hand-made wrong candidates**: one per "doesn't count" case in the guidelines (a timeout alone, an unused library, a metrics registry mistaken for tracing). It rejected **every one** of them, 30 of 30 across the four areas, each time naming the guideline's reason.

### Everything to Claude: same recall, worse precision, higher cost

To test whether rules are needed at all, we built a mode that sends *every file* to Claude, with only each pattern's one-line definition and no rule first. The system prompt was simply:

> *"You receive one file from one service, with line numbers, and a list of TC patterns, each with a one-line definition. Find every place in this file that is an instance of a listed pattern... For each finding return: pattern, line_start, line_end, evidence, tc_confidence (1–5)."*

```
PetClinic, Haiku        rules + Claude     every file to Claude
observability           1.00 precision     0.80   ($0.0016 vs $0.0208)
contracts               0.93               0.89   ($0.0060 vs $0.0155)
resilience              1.00               0.75–0.82 ($0.0048 vs $0.0112)
```

Recall stayed at 1.00 everywhere: Claude found every real instance. But it also flagged things the guidelines exclude, such as a resilience library declared but never used, a fallback endpoint on its own, and metrics configuration. It cost 2 to 13 times more, and observability needed 225 calls instead of 8. **A bigger model made it worse, not better:** Sonnet reached only 0.60–0.64 precision on resilience, at about 15 times Haiku's cost. The rules' value is that they turn "read everything" into "check these few places", and the frozen prompts carry the guideline's judgement that a one-line definition can't.

### Haiku or Sonnet? Only one area could tell them apart

On abstraction, observability and resilience, both models gave the same verdict on every candidate. Sonnet cost **12 to 18 times more** per candidate. Contracts was the exception: Sonnet kept all 16 real data classes, while Haiku kept 13. Because the whole held-out run would cost well under a dollar either way, the team chose Sonnet for every category there, keeping one model across all results.

### Caching made re-runs free, and consistency was mostly solid

Re-running any area's full experiment used **zero new tokens and cost $0**, because every answer came from the response cache. Asked the same question five times, Haiku's yes/no never changed, except on three borderline contracts classes. One of them got "yes" only 2 times out of 5.

After the held-out run, so it couldn't affect the scored results, we tested what fixes that. We added **service context** to the prompt: the service's role, which other services call it, and the file's git history. With context, Haiku's contracts recall on the dev set went from **0.81 to 0.94**, and all three unstable answers became 5 out of 5. Without context, Claude had rejected them as "used in a single service". The context line *"Downstream consumers: 2 (api-gateway, genai-service)"* supplied exactly the cross-service evidence the snippet lacked.

### The held-out test: where the rules fit, they worked; where they didn't, nothing did

On the held-out set (32 labels across 9 patterns), scored once on Sonnet for **$0.12 in total**:

- Recall was 1.00 on 6 of the 9 patterns: tracing, structured logging, event schemas, health checks, circuit breakers, and the course repository's 11 data contracts.
- Precision was 1.00 on 4 patterns: Contracts dropped to 0.61 and circuit breakers to 0.50.
- Three patterns were missed completely: the gateway (1 label), sagas (1) and externalised configuration (6). For all three, the rules produced no candidate at all.
- Claude removed 1 of the 9 false finds, lifting circuit breakers from 0.50 to 0.67.

Every miss traces back to a rule meeting code written in a way it wasn't designed for:

- Externalised configuration in one repository is switched on only at container start, in each service's Docker run script (`-Dspring.config.import=optional:configserver:...`). The line in `application.yml` is commented out. The rule reads config files, not run scripts.
- The saga was a status-driven choreography. The order service joins replies in a Kafka Streams pipeline and marks orders for rollback, and the other services undo their steps inside ordinary listeners. The rule expected a starting service with its own compensating listener, and doesn't read Kafka Streams.
- The gateway in the course repository forwards requests over a message broker instead of declaring Spring Cloud Gateway routes, which is what the rule looks for.

The precision drops follow the same theme. Six of contracts' seven false finds were data classes used only by an outside client, or only inside one service; the seventh was a topic-setup class, not a message. Nothing in the snippet showed *who reads them*, so neither the rule nor Claude could tell. Circuit breakers' false finds came from one configuration block that the rule split into three candidates.

---

## Limitations

- Small samples: Patterns have 1 to 16 labels each. A perfect score on one gateway proves very little.
- Optimistic dev numbers: The rules, the prompts and the labels all follow the same guideline, and the rules were tuned on PetClinic.
- A thin test set: Even after adding three repositories, feature flags and custom metrics have no held-out positives, so their accuracy is unknown. Feature flags only appeared in single-app demos, never in a microservice repository we could find.
- Close domains: Most test repositories are checkout or ordering systems over Kafka.
- Labels that weren't fully blind: one second labeller had already seen the primary label, and two other second labels were made after a survey we ran to choose the extra test repositories. We flagged them, but they weaken the agreement numbers slightly.
- Self-reported confidence: Claude's 1–5 rating is uncalibrated.
- Agreement statistics on a skewed sample: On PetClinic, 9 of 11 sampled labels agreed, but Cohen's kappa came out at 0.00, because almost every sampled label is a "yes" and kappa is unstable with so few "no"s. Held-out, 12 of 12 agreed.

---

## Next steps

Each of these comes straight from a result above:

- Read configuration set at launch: Teach the externalised-config rule to read Docker and run scripts. It missed all 6 held-out labels.
- Detect choreography sagas: Handle event-driven sagas with no orchestrator, including Kafka Streams.
- Widen the gateway rule beyond Spring Cloud Gateway route declarations.
- Show who reads a record: Put the receiving call into the contracts snippet. That's the gap behind both Haiku's dev misses and the held-out false finds.
- Make service context the default, and test it on held-out data. On the dev set it fixed Haiku's weakest area.
- Put team rulings into the prompts: Claude kept five data classes our guideline had explicitly ruled out.
- Try the Batch API for cheaper bulk runs.

---

## Artifacts

Everything is in the repository: **https://github.com/Vatsalya2003/Tc_Detector**

- The pipeline: scanner, 12 rules, the Claude wrapper (with response cache, cost log and the everything-to-Claude mode), evaluator and cost report. 705 offline unit tests, run on every pull request.
- The candidate and label formats, as JSON Schemas with validators. Add a rule and the rest of the pipeline just works.
- The labelling kit: the guideline with edge cases and a change log, plus an agreement tool that draws the blind sample, merges answers and computes kappa.
- 74 labels across 5 repositories, each pinned to an exact commit.
- A held-out runbook: the step-by-step scored run, with a guard in the resilience rules and the everything-to-Claude tool that refuses to run on a test repository unless explicitly told to.
- Every experiment's raw outputs, prompts and prompt log. Re-running any of them is free, thanks to the cache.

In total, every experiment in this article cost **about $1** in Claude calls.

---

*Built as a course project for CS6510 Advanced Software Development.*
