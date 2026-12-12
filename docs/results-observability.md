# Results: observability (dev set)

Owner: A (Vatsalya). Patterns: `distributed-tracing`, `structured-logging` and
`custom-metrics` (all observability). Run on 2026-12-01 on the **development set only**:
PetClinic at `e8b747a`, plus 6 hand-made wrong candidates. The held-out set is scored
once, after the Dec 1 freeze (`docs/heldout-run.md`; results in
[Test set (held-out)](#test-set-held-out)):
- The course repo has 0 observability labels, so every candidate there is a false
  positive: a precision result only.
- `distributed-tracing` is also scored on `distributed-transactions-kafka`, and
  `structured-logging` on `spring-kafka-microservices-app` (runbook section 8). Neither
  repo is labelled for `custom-metrics`.

Claude prompt: `stage3-observability-v2`, frozen after the v1/v2 comparison in
`docs/prompt-log.md`. Raw outputs: `results/observability/dev/`.
Total cost of everything below, the prompt comparison included: **$0.08** ($0.06 on
2026-12-01, plus $0.02 for Experiment 2 on 2026-12-04).

## In one paragraph

The rules found every labelled instance in PetClinic (5 services with a tracing dependency,
3 `@Timed` annotations) and made no false finds. Claude agreed with all of them, so adding
Claude changed nothing on this data. It also turned down all 6 hand-made wrong candidates,
such as the Prometheus registry or the `TimedAspect` bean. The small and mid-size models
gave the same answers, and the small one was about 18 times cheaper. Running the same input
again cost nothing, because of the response cache. Asking the same question five times
always gave the same yes/no answer. Sending every file to Claude instead of running the
rules first (Experiment 2) found the same instances but added 2 false positives, at about
13 times the cost. These numbers look good, but they are **optimistic**; the gaps below
explain why.

## What we found

**1. Rules only vs. rules + Claude.** On PetClinic both score precision 1.00 and recall
1.00 for `distributed-tracing` (5/5) and `custom-metrics` (3/3). `structured-logging` has
nothing to score: PetClinic has no correlation-ID setup, so there are no candidates and no
labels. Claude confirmed all 8 candidates, so it removed nothing. On the 6 wrong candidates
it said no every time, citing the guideline's reason, so it would catch those mistakes if
a rule made them.

**2. Everything to Claude vs. rules first.** On 2026-12-01 this was blocked: the wrapper
only accepted rule candidates. `tc-find` (#50) added the input path, and it was run on
2026-12-04: same recall, lower precision, about 13 times the cost. See
[Experiment 2](#experiment-2-everything-to-claude-2026-12-04) below.

**3. Small vs. mid-size model** (`claude-haiku-5-5` vs `claude-sonnet-5-5`). Both
confirmed 8/8, rejected 6/6, and agreed on every verdict and category. Sonnet's confidence
was one point higher on 4 of the 14 and the same on the rest. Cost per candidate: Haiku
about $0.0002, Sonnet about $0.0031 (around 18×). On this data, the cheaper model is enough.

**4. Caching.** Running all 28 calls again used 0 new tokens and cost $0, saving $0.046.
Separately, Anthropic's prompt cache roughly halved the first runs' cost, because every
call shares the same long system prompt: it saved about $0.002 on Haiku and $0.048 on
Sonnet. The Batch API wasn't tried: the wrapper has no way to use it.

**5. Consistency.** Haiku answered each of the 14 candidates 5 times (70 answers). The
yes/no answer never changed, for any pattern. Confidence moved by one point on 4
candidates, and the category was always `observability`.

## Experiment 2: everything to Claude (2026-12-04)

`tc-find` (#50, prompt `find-v1`) sent every one of PetClinic's 75 scanned files (build,
config, logging and main Java files in the 8 services) to `claude-haiku-5-5`, once per
pattern (`--group per-pattern`, `--no-fallbacks`, cache on), with no rules first. Scored
with `eval.score --pattern` against `ground_truth/petclinic.json`. Raw outputs:
`results/observability/dev/exp2-everything/`.

| Arm | group | candidates | TP | FP | TC labels | found | precision | recall |
|---|---|---|---|---|---|---|---|---|
| rules only | custom-metrics | 3 | 3 | 0 | 3 | 3 | 1.00 | 1.00 |
| rules only | distributed-tracing | 5 | 5 | 0 | 5 | 5 | 1.00 | 1.00 |
| Haiku per-pattern | custom-metrics | 5 | 3 | 2 | 3 | 3 | **0.60** | 1.00 |
| Haiku per-pattern | distributed-tracing | 5 | 5 | 0 | 5 | 5 | 1.00 | 1.00 |

`structured-logging` has 0 labels and 0 candidates in both arms (75 calls, no findings),
so it isn't in the table. Rules + Claude (Experiment 1) scores the same as rules only:
Claude confirmed all 8.

| | Rules only | Rules + Claude (Exp. 1) | Everything to Claude (Exp. 2) |
|---|---|---|---|
| Claude calls | 0 | 8 | 225 |
| Cost | $0 | $0.0016 | $0.0208 |
| Precision / recall, tracing + metrics | 1.00 / 1.00 (8/8) | 1.00 / 1.00 (8/8) | 0.80 / 1.00 (8/10) |

- **False positives (2):** `MetricConfig.java` lines 13-21 in customers-service and in
  visits-service, the `commonTags` customizer and the `TimedAspect` bean. GUIDELINES.md says
  neither counts. Claude gave both confidence 2, and its own evidence says the file defines
  no metric. `find-v1` sends only each pattern's "What it is" line, without the guideline's
  exclusions; the frozen Stage 3 prompt, which has them, rejected the same lines (two of the
  hand-made negatives).
- **Misses:** none. All 3 `@Timed` lines and all 5 tracing services were found.
- **Some tracing evidence is weak.** Of 8 tracing findings, 5 are the
  `spring-boot-starter-zipkin` pom entries (confidence 4-5) and 3 are guesses about
  `WebClient.Builder` (confidence 1-2) in api-gateway and genai-service. Tracing is matched
  per service, so the guesses merged into candidates that were already right and cost
  nothing here; matched by line they would be 3 more false positives.
- **Cost:** $0.0208 for 225 calls ($0.00009 per call; answers averaged 73 output tokens),
  about 13 times the rules + Claude arm and 28 times as many calls. The dry run estimated
  $0.095: real answers were shorter than its 600-token guess, and each file was read from
  the prompt cache for its second and third pattern.
- **Confidence cut-off, a hint only** (chosen after seeing these results, not applied):
  keeping findings with confidence 3 or more gives 8/8 (1.00 / 1.00); 4 or more also drops
  two real `@Timed` finds (6/6, recall 0.75).
- **The two arms saw different context (#48).** Experiment 1's Stage 3 prompts ran on
  2026-12-01, before #48 filled in role, consumers and git history, so those were "unknown"
  there. `find-v1` doesn't use that context at all (#48 changed only the Stage 3 path), so
  the arms differ in context as well as in input.

On this data the rules prefilter wins: the same recall, no false positives, and about a
thirteenth of the cost.

## Test set (held-out)

The one scored run (`docs/heldout-run.md`), on 2026-12-06 by B (Abhi) on `main` at
`92285d3`: `claude-sonnet-5-5` (#49), effort `medium`, `--no-fallbacks`, the frozen
`stage3-observability-v2`, no cached verdicts. Nothing was changed or re-run because of the
results (`results/heldout/RUN.md`). Raw outputs: `results/heldout/` for the course repo and
`results/heldout/<repo>/` for the added repos.

| Repo | Pattern | TC labels | Candidates | Rules only P / R | Rules + Claude P / R |
|---|---|---|---|---|---|
| `distributed-transactions-kafka` | `distributed-tracing` | 3 | 3 | 1.00 / 1.00 | 1.00 / 1.00 |
| `spring-kafka-microservices-app` | `structured-logging` | 3 | 3 | 1.00 / 1.00 | 1.00 / 1.00 |
| course repo (`week6-events`) | all three | 0 | 0 | n/a: 0 false positives | n/a |

- **Distributed tracing:** one candidate per service (order, payment and stock). Claude
  confirmed all 3, at confidence 4-5.
- **Structured logging:** three config files (api-gateway `application.properties`,
  discovery-server and product-service `application.yaml`). Claude confirmed all 3, at
  confidence 4. This is the pattern's first score on real code.
- **Course repo:** 0 observability labels, and the rules made 0 candidates, so there are no
  false positives. With nothing to find, recall can't be measured.
- **`custom-metrics` is unmeasurable.** No test repo has a label for it: the course repo has
  none, and the two added repos aren't labelled for it.
- **Not scored:** on `spring-kafka-microservices-app` the rules also made 7
  `distributed-tracing` candidates. That repo isn't labelled for tracing, so `keep` dropped
  them before the Claude step (runbook section 8): they count as neither right nor wrong.
  They are in `candidates/observability-all.jsonl`.
- **Cost:** 6 Claude calls, all new, **$0.0214**: $0.0132 on
  `distributed-transactions-kafka` and $0.0082 on `spring-kafka-microservices-app`, from
  their cost logs. The course repo cost $0 (0 candidates). This is on top of the $0.08
  above; the whole held-out run, all areas, cost $0.1192.
- **Same as dev:** Claude confirmed every candidate, so rules + Claude scored the same as
  rules only. The numbers are small: 6 candidates against 6 labels.

## Known gaps

- **`structured-logging` has no dev data.** PetClinic has no correlation-ID logging, so
  on the dev set this pattern was tested only by the rule's synthetic tests and one
  hand-made negative (the default `logback-spring.xml`). Its only score on real code is
  the held-out one: 1.00 / 1.00 on `spring-kafka-microservices-app` (3 of 3, see
  [Test set (held-out)](#test-set-held-out)).
- **The wrong candidates are hand-made.** The rules never produced a wrong candidate on
  PetClinic, so the 6 negatives were written from the guideline's "doesn't count" cases.
  They show the prompt can reject those cases, not how often a rule makes them.
- **Context is thin.** Role and consumers are "unknown" in every prompt, and git history
  is "unknown" for the 5 service-level tracing candidates. Claude decides from the rule's
  evidence alone. (Wrapper owner: Neil.)
- **`tc_signals` aren't all in the snippet.** Some signals (dashboards, "trace IDs
  propagated") describe what would show the benefit, not what the code shows. The
  `stage3-abstraction-v2` rule "only list signals that appear in the snippet" would fix
  this in a v3; v2 is kept frozen.
- **Dev numbers are optimistic.** The rules, the prompt and the labels all follow the same
  guideline; PetClinic has few instances (5 tracing services, 3 timers); and every real
  candidate was a true positive.
- **The Dec 1 runs used branch code.** Experiments 1 and 3-5 ran from the branches
  `vatsalya/s2-custom-metrics` (the rule) and `vatsalya/s2-observability-prompt` (the
  prompt) before they merged as #39 and #40; both are on `main` now.
