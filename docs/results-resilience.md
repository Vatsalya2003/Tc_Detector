# Results: resilience (dev set)

Owner: C (Neil). Patterns: `circuit-breaker-retry` and `health-checks` (automation) and
`saga` (modularity). Run on 2026-12-04 and 2026-12-05 on the **development set only**:
PetClinic at `e8b747a`, 10 hand-made wrong candidates, and the synthetic saga fixture
`tests/fixtures/saga_repo`. The held-out course repo is scored once, in the shared
held-out run (`docs/heldout-run.md`).

Claude prompt: `stage3-resilience-v2`, frozen after the v1/v2 comparison in
`docs/prompt-log.md`. Experiments 1 and 3-5 ran on `main` with #48 reverted (#57), so role,
consumers and git history are "unknown", as in every other area's dev runs. Raw outputs:
`results/resilience/dev/`. Total cost of everything below: **$0.57**, of which $0.47 is
Experiment 2.

## In one paragraph

The rules found every labelled instance in PetClinic (4 circuit-breaker/retry blocks in the
api-gateway, 5 services with actuator) and made no false finds; PetClinic has no saga, and the
saga rule finds none. Claude, with the frozen prompt, agreed with all 9, confirmed the 3
fixture sagas, and turned down all 10 hand-made wrong candidates, such as a timeout alone, an
unused resilience4j dependency or a choreography participant. Haiku and Sonnet gave the same
answer on all 22, and Haiku was about 15 times cheaper. Running the same input again cost
nothing, and asking the same question five times never changed the yes/no answer. Sending
every file to Claude instead of running the rules first found the same instances but added
false positives, at 2 to 44 times the cost of the rules + Claude arm. These numbers look perfect, but they are
**optimistic**; the gaps below explain why.

## What we found

**1. Rules only vs. rules + Claude** (`exp1-rules-vs-claude/`, Haiku, frozen v2). On
PetClinic both arms score precision 1.00 and recall 1.00: `circuit-breaker-retry` 4/4,
`health-checks` 5/5. On the saga fixture both score 3/3 (owner-written labels: a check that
the code does what was intended, not accuracy). Claude confirmed all 12, so it removed nothing
on real rule output. It rejected all 10 hand-made negatives at confidence 4-5, each citing the
guideline's reason, so it would catch those mistakes if a rule made them. The v1 prompt, with
no pattern guidance, accepted 3 of them (`prompts-v1-vs-v2/`).

**2. Everything to Claude vs. rules first** (`exp2-everything-to-claude/`, `tc-find`,
`find-v1`). Every scanned PetClinic file went to Claude, either with all three patterns in one
call ("together") or one pattern per call ("per-pattern").

| Arm | Precision | Recall | Cost |
|---|---|---|---|
| Rules only | 1.00 (9/9) | 1.00 | $0 |
| Rules + Claude (Haiku, Exp. 1) | 1.00 (9/9) | 1.00 | $0.0048 |
| Haiku, together / per-pattern | 0.75 (9/12) / 0.82 (9/11) | 1.00 | $0.013 / $0.011 |
| Sonnet, together / per-pattern | 0.60 (9/15) / 0.64 (9/14) | 1.00 | $0.21 / $0.17 |

Every false positive is on the v2 prompt's "What is NOT credit" list, which `find-v1` doesn't
have: the resilience4j dependency in a `pom.xml`, the `FallbackController`, a fallback method
on its own, and (Sonnet) `admin-server` as a health check. Per-pattern was more precise and
cheaper for both models, because each file is read from the prompt cache for its second and
third pattern. Sonnet over-reports compared with Haiku. On the saga fixture every run found
the 3 sagas and also flagged the choreography participant `warehouse-service`. PetClinic gave
0 saga findings, which is correct. A confidence cut-off of 4 gives Haiku per-pattern 9/9, but
it was chosen after seeing the results, so it is a lead, not a tuned setting.

**3. Small vs. mid-size model** (`exp3-models/`, `claude-haiku-5-5` vs `claude-sonnet-5-5`,
frozen v2). Both confirmed 9/9 and 3/3 and rejected 10/10: **verdict agreement 22/22**, same
category 22/22. Sonnet's confidence was one point lower than Haiku's on 5 real candidates
(4 health-checks services and `orders-service`) and on the participant negative, and one
point higher on 2 negatives; the same on the rest. Cost per
candidate: Haiku about $0.0002, Sonnet about $0.0032 (around 15×). On this data the cheaper
model is enough.

**4. Caching** (`exp4-cache/`). Running all 44 calls (both models) again used 0 new tokens and
cost $0, saving $0.075; the verdicts were identical. Separately, Anthropic's prompt cache
read the long v2 system prompt from cache on 21 of the 22 first calls per model (2,281 tokens
each), which saved about $0.004 on Haiku (about 47%) and $0.085 on Sonnet (about 55%). The
Batch API wasn't tried: the wrapper has no batch path.

**5. Consistency** (`exp5-consistency/`). Haiku answered each of the 22 candidates 5 times
(110 answers). The yes/no answer never changed, and the category was always right. Confidence
moved by one point on 5 candidates (api-gateway health-checks, visits-service, orders-service,
the timeout negative and the participant negative). Cost: $0.019 (the first repeat came from
the Experiment 1 cache).

## Known gaps

- **`saga` has no real dev data.** Neither PetClinic nor the course repo has a saga, so on
  the dev side it is tested only on the synthetic fixture, whose labels the rule owner wrote
  from the same guideline the rule follows. Real saga labels exist only in the held-out set,
  on the added repo `distributed-transactions-kafka`; on the course repo every saga candidate
  is a false positive.
- **The wrong candidates are hand-made.** The rules never produced a wrong candidate on
  PetClinic, so the 10 negatives were written from the guideline's "doesn't count" cases and
  the rules' documented exclusions. They show the prompt can reject those cases, not how often
  a rule makes them. Experiment 2 suggests these are the mistakes an LLM-only approach makes.
- **Context is thin.** Role and consumers are "unknown" in every prompt, and git history is
  "unknown" for the service-level candidates. #48 adds them; it was reverted (#57) so the
  held-out run matches these dev results, and "context vs no context" runs after it re-lands.
- **Dev numbers are optimistic.** The rules, the prompt and the labels all follow the same
  guideline; PetClinic has few instances (4 breaker blocks, all in one service, and 5 actuator
  services); and every real candidate was a true positive.
- **Experiment 2 saw an older fixture.** It ran before `rewards-service` (a participant
  publishing through a separate publisher class) was added to the fixture in #53, so its saga
  numbers don't include that case. Experiments 1 and 3-5 use the current fixture.
