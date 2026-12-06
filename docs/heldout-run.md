# Held-out run: the one scored run on the test set

Owner: B (Abhi, evaluation). This is the single scored run of every category on the held-out
test set, `cs6510-checkout-microservices` at `241caa7` (`week6-events`), plus the three repos added
on 2026-12-06 for the patterns the course repo has no positives for (section 8). Each area's own
recipe (e.g. `docs/experiments-abstraction.md`) covers its extra experiments. This file is the
shared core that every category goes through once, the same way.

**Run it once. Don't change rules, prompts, models or labels because of what it shows.** The
test set is scored once (CLAUDE.md, `targets.yaml` role `test`). If something is broken, stop,
write down what happened, and decide as a team before anything is re-run.

## 1. Before you start: every box must be ticked

Nothing in this section touches the held-out repo.

**Labels** (`ground_truth/cs6510-checkout-microservices.json`)
- [x] B's patterns, primary A: #37 merged (11 `immutable-data-contracts` labels)
- [x] D's patterns, primary C (Neil): #61 merged (1 `gateway` label; 0 `externalised-config`, 0 `feature-flags`)
- [x] A's and C's patterns: 0 labels, logged in `LABELLING_LOG.md` (done: #29, #36)
- [x] Held-out agreement sample drawn (seed 2026) and merged: #66, #71, #74. 4 of 4 agree.
- [ ] The label file is frozen. Any later change goes in the GUIDELINES.md change log.

**Labels for the added test repos** (section 8; each repo is labelled only for its listed patterns)
- [x] The two Kafka repos pinned in `targets.yaml` (#62); `spring-cloud-demo` pinned (#75)
- [x] C's patterns (`saga`, `health-checks`, `circuit-breaker-retry`), primary B: #63 merged
- [x] B's pattern (`event-schema-versioning`), primary A: #68 merged
- [x] A's patterns (`distributed-tracing`, `structured-logging`), primary D: #72, #73 merged
- [x] D's pattern (`externalised-config`) on `spring-cloud-demo`, primary C: #75 merged. It replaces
      Piggy Metrics (#64), which rules had been run on.
- [ ] Agreement samples (seed 2026). Kafka repos: drawn (#76); D's and C's rows answered (#78,
      #80); A's 3 rows pending. `spring-cloud-demo`: not drawn yet; B is second labeller. The
      samples measure the labels, so they don't block the run.
- [ ] Nobody has run any rule on any of the three repos. If someone has, say so on the PR before
      the run, as was done for Piggy Metrics (#64).

**Rules** (all on `main`)
- [x] abstraction: `gateway`, `externalised_config`, `feature_flags` (done: #30–#32)
- [x] observability: `tc-rules-observability`, all three rules (done: #39)
- [x] contracts: the three rules. #44 (scanner refactor) is optional: on PetClinic its output is
      byte-for-byte the same, and on `week6-events` it reads the same files.
- [x] resilience: `tc-rules-resilience`: `circuit-breaker-retry`, `health-checks` (#52) and
      `saga` (#53). The course repo has 0 saga labels, so every saga candidate is a false positive.

**Prompts** (`src/tc_detector/llm/prompts.py` on `main`)

| Area | Frozen prompt | Merged? |
|---|---|---|
| abstraction | `stage3-abstraction-v2` | yes |
| observability | `stage3-observability-v2` | yes (#40) |
| contracts | `stage3-contracts-v2` | yes (#46) |
| resilience | `stage3-resilience-v2` | yes (#55; frozen by Experiment 1, `docs/prompt-log.md`) |

**Team decisions**
- [x] Model for the Claude step (#49): **Sonnet for every category**, 3–1 (Neil, Vatsalya, Abhi;
      Karan voted Haiku). The models agreed on every verdict for abstraction, observability and
      resilience, but on contracts Haiku drops 3 of 16 true DTOs. `MODEL` in section 2 is set.
- [x] #48 (role/consumers/history context) is **not on `main`** for this run, so the held-out
      inputs match what every dev comparison measured (agreed on #48). It merged early, on
      2026-12-04, and was reverted before the run (Neil agreed on #48). Check: `grep -c service_facts
      src/tc_detector/llm/context.py` prints 0.
- [x] #43 (`score.py --category`) merged. Without it, every score below would count other
      owners' labels as missed.

**Setup**
- [ ] `uv sync` done, `.env` holds `ANTHROPIC_API_KEY`, and `uv run python scripts/check_api_key.py`
      passes.
- [ ] Budget: under $1 in total expected (section 5). Check the candidate counts after step 3 first.

**Rehearsed on the dev set** (2026-12-02, PetClinic instead of the course repo, sections 3 and 6
only, no API calls). The rules gave 8 abstraction, 8 observability, 17 contracts and 4 resilience
candidates. Scored per area, abstraction, observability and contracts came out 1.00 / 1.00.
Resilience came out 1.00 / 0.44: `circuit-breaker-retry` was 4/4, and `health-checks` was 0/5
because it had no rule yet. An empty candidates file goes through `tc-attribute` without error.
Re-run for resilience on 2026-12-04, after #52: 9 candidates, 1.00 / 1.00 (`circuit-breaker-retry`
4/4, `health-checks` 5/5).

**Rehearsed again on 2026-12-05** on `main` at `1a1044d` (after #53, #55, #56 and the #48 revert
in #57), same set-up. The rules gave 8 / 8 / 17 / 9 candidates, 42 in total against 42 labels, and
every area came out 1.00 / 1.00. `saga` runs inside `tc-rules-resilience` and gives 0 on PetClinic.
Also checked:
- The step-3 resilience line, `--held-out` included, exits 0 on a dev target too.
- Every prompt version in section 4 exists in `prompts.py`, as do `stage3-resilience-v1` and `-v2`.
- Every flag sections 4 and 6 pass to `tc-attribute` and `eval.report` exists.
- The #48 check in section 1 prints 0.

An empty candidates file writes an empty verdicts file and no cost log. That is fine unless every
area has 0 candidates; the contracts rules alone should rule that out on the course repo.

## 2. Set up (bash, from the repo root)

```bash
set -euo pipefail
uv run python scripts/clone_targets.py          # every target at its pinned commit
NAME=cs6510-checkout-microservices                # the targets.yaml name: labels use this
SHA=241caa78568f1fb19056b85d318adfd07f8326b0
REPO=targets/$NAME/week6-events                   # the targets.yaml `path:`
LABELS=ground_truth/$NAME.json
OUT=results/heldout
MODEL=claude-sonnet-5-5                           # decided on #49
test "$(git -C targets/$NAME rev-parse HEAD)" = "$SHA" || { echo "wrong commit"; exit 1; }
uv run python -c "from tc_detector.contracts.label import load_labels; print(len(load_labels('$LABELS')), 'labels')"
mkdir -p $OUT/candidates $OUT/claude
```

Always pass `--repo-name $NAME --commit $SHA`. Otherwise candidates are named after the folder
(`week6-events`), nothing matches the labels, and every score comes out 0 without an error.
`tc-rules-resilience` also needs `--held-out`: since #52 it refuses the `role: test` target
without it (exit 2), and `set -e` would stop the run there.

## 3. Rules (free, no API calls)

```bash
for rule in gateway externalised_config feature_flags; do
  uv run python -m tc_detector.rules.abstraction.$rule $REPO --repo-name $NAME --commit $SHA
done > $OUT/candidates/abstraction.jsonl
uv run tc-rules-observability --repo $REPO --repo-name $NAME --commit $SHA --out $OUT/candidates/observability.jsonl
for rule in immutable_data_contracts versioned_api event_schema_versioning; do
  uv run python -m tc_detector.rules.contracts.$rule $REPO --repo-name $NAME --commit $SHA
done > $OUT/candidates/contracts.jsonl
uv run tc-rules-resilience --repo $REPO --repo-name $NAME --commit $SHA --held-out \
  --out $OUT/candidates/resilience.jsonl
wc -l $OUT/candidates/*.jsonl                     # N per area, for the cost check in section 5
```

## 4. Claude (one frozen prompt per area, one model)

```bash
attr() {  # attr <area> <prompt-version>
  uv run tc-attribute $OUT/candidates/$1.jsonl --repo $REPO --model $MODEL --effort medium \
    --no-fallbacks --prompt-version $2 --cost-log $OUT/claude/cost_log.jsonl \
    --out $OUT/claude/verdicts-$1.jsonl
}
confirmed() {  # confirmed <area>: keep the candidates Claude said yes to
  python3 -c "import json,sys; ok={json.loads(l)['candidate_id'] for l in open(sys.argv[2]) if json.loads(l)['is_tc'] is True}; open(sys.argv[3],'w').writelines(l for l in open(sys.argv[1]) if json.loads(l)['id'] in ok)" \
    $OUT/candidates/$1.jsonl $OUT/claude/verdicts-$1.jsonl $OUT/claude/confirmed-$1.jsonl
}
attr abstraction   stage3-abstraction-v2   && confirmed abstraction
attr observability stage3-observability-v2 && confirmed observability
attr contracts     stage3-contracts-v2     && confirmed contracts
attr resilience    stage3-resilience-v2    && confirmed resilience
```

An area with 0 candidates writes empty files and costs nothing.

## 5. Cost check (do this before section 4)

Measured on the dev set, prompt v2, effort `medium`, per candidate: Haiku about $0.0003, Sonnet
about $0.0036. With N candidates in total from step 3:

| N | Haiku | Sonnet |
|---|---|---|
| 20 | $0.006 | $0.07 |
| 50 | $0.015 | $0.18 |
| 100 | $0.03 | $0.36 |

If N is over 150, stop and check with the team before running section 4 on Sonnet.

## 6. Score (each area against its own categories)

```bash
score() {  # score <area> <category...>
  echo "## $1: rules only"
  uv run python -m tc_detector.eval.score --candidates $OUT/candidates/$1.jsonl --labels $LABELS \
    --category "${@:2}" || echo "(nothing to score)"
  echo "## $1: rules + Claude ($MODEL)"
  uv run python -m tc_detector.eval.score --candidates $OUT/claude/confirmed-$1.jsonl --labels $LABELS \
    --category "${@:2}" || echo "(nothing to score)"
}
{
  score abstraction   abstraction configurability
  score observability observability
  score contracts     api-stability modularity
  score resilience    automation modularity
} > $OUT/scores.txt
uv run python -m tc_detector.eval.report --cost-log $OUT/claude/cost_log.jsonl \
  --verdicts $OUT/claude/verdicts-*.jsonl --candidates $OUT/claude/confirmed-*.jsonl \
  --labels $LABELS > $OUT/report.md
```

`modularity` covers two areas: contracts' `event-schema-versioning` and resilience's `saga`.
Use `--pattern` instead of `--category` if the two need to be told apart. `score.py` refuses a
category that matches no candidate and no label. If it refuses, report that category as
"nothing to score".

## 7. Report

What the labels already say about the test set (`LABELLING_LOG.md`):

| Category | Positive labels | Report |
|---|---|---|
| observability | 0 | Recall unmeasurable. Every candidate is a false positive: report the count as a precision result |
| automation (resilience) | 0 | Same as observability |
| modularity (`saga`, `event-schema-versioning`) | 0 | Same as observability |
| api-stability (`immutable-data-contracts`) | 11 | Precision and recall |
| abstraction (`gateway`) | 1 | Precision and recall, but recall rests on one label |
| configurability (`externalised-config`, `feature-flags`) | 0 | Same as observability. `externalised-config` is measured on `spring-cloud-demo` instead (section 8). `feature-flags` has no positives in any test repo: unmeasurable |

- Put the numbers in each area's results doc under a "Test set" heading, next to the dev
  numbers, with the total from `$OUT/claude/cost_log.jsonl`.
- Report precision **and** recall for rules only and for rules + Claude, and say which model.
- Call out where test differs from dev, without "fixing" anything.
- Commit `$OUT` as it is: candidates, verdicts, cost log, scores and report.

## 8. The added test repos

Run this in the same shell, after sections 2–6: it reuses `MODEL`, `attr` and `confirmed`, and
the section 5 cost check counts these candidates too. Each repo is labelled **only** for the
patterns below (`targets.yaml`, `LABELLING_LOG.md`), so:

- Only the rule areas with a labelled pattern run, and `keep` drops every candidate for any other
  pattern before the Claude step. Those candidates have no labels to match, so they would count
  as false positives, and sending them to Claude would pay for verdicts nobody scores.
- Scoring is one `--pattern` call per labelled pattern, never `--category`.

| Repo | Commit | Patterns (area) |
|---|---|---|
| `distributed-transactions-kafka` | `eac0785` | `distributed-tracing` (observability), `event-schema-versioning` (contracts), `saga`, `health-checks` (resilience) |
| `spring-kafka-microservices-app` | `5b747e4` | `structured-logging` (observability), `circuit-breaker-retry` (resilience) |
| `spring-cloud-demo` | `736c72a` | `externalised-config` (abstraction) |

None of the three has a `path:`, so `REPO` is the whole checkout. `--repo-name` and `--commit` are
still passed, as in section 2.

**Rehearsed on 2026-12-06** on PetClinic instead, with the helpers below copied from this file,
the first repo's steps, and `attr` replaced by a stub (no API calls). `keep` cut observability
from 8 candidates to 5 (`distributed-tracing` only). `distributed-tracing`, `health-checks` and
`circuit-breaker-retry` each came out 1.00 / 1.00. `event-schema-versioning` (0 candidates, 0
labels on PetClinic) printed "(nothing to score)" and the run went on. `report` wrote its file.
The `spring-cloud-demo` block was rehearsed the same way on PetClinic: the `externalised_config` rule
gave 7 candidates, `keep` kept all 7, and `externalised-config` came out 1.00 / 1.00.

```bash
added_setup() {  # added_setup <name> <sha>: point NAME, SHA, REPO, LABELS and OUT at one repo
  NAME=$1; SHA=$2; REPO=targets/$NAME; LABELS=ground_truth/$NAME.json; OUT=results/heldout/$NAME
  test "$(git -C $REPO rev-parse HEAD)" = "$SHA" || { echo "$NAME: wrong commit"; return 1; }
  mkdir -p $OUT/candidates $OUT/claude
}
keep() {  # keep <area> <pattern...>: only the candidates for this repo's labelled patterns
  python3 -c "import json,sys; ok=set(sys.argv[3:]); open(sys.argv[2],'w').writelines(l for l in open(sys.argv[1]) if json.loads(l)['pattern'] in ok)" \
    $OUT/candidates/$1-all.jsonl $OUT/candidates/$1.jsonl "${@:2}"
}
pscore() {  # pscore <area> <pattern>: one pattern, rules only and rules + Claude
  echo "## $NAME $2: rules only"
  uv run python -m tc_detector.eval.score --candidates $OUT/candidates/$1.jsonl --labels $LABELS \
    --pattern $2 || echo "(nothing to score)"
  echo "## $NAME $2: rules + Claude ($MODEL)"
  uv run python -m tc_detector.eval.score --candidates $OUT/claude/confirmed-$1.jsonl --labels $LABELS \
    --pattern $2 || echo "(nothing to score)"
}
report() {  # the same report as section 6, for the current repo
  uv run python -m tc_detector.eval.report --cost-log $OUT/claude/cost_log.jsonl \
    --verdicts $OUT/claude/verdicts-*.jsonl --candidates $OUT/claude/confirmed-*.jsonl \
    --labels $LABELS > $OUT/report.md
}

added_setup distributed-transactions-kafka eac0785df5cc99122360fd45f7cd7b99581ac45b
uv run tc-rules-observability --repo $REPO --repo-name $NAME --commit $SHA \
  --out $OUT/candidates/observability-all.jsonl
uv run python -m tc_detector.rules.contracts.event_schema_versioning $REPO --repo-name $NAME \
  --commit $SHA > $OUT/candidates/contracts-all.jsonl
uv run tc-rules-resilience --repo $REPO --repo-name $NAME --commit $SHA --held-out \
  --out $OUT/candidates/resilience-all.jsonl
keep observability distributed-tracing
keep contracts     event-schema-versioning
keep resilience    saga health-checks
wc -l $OUT/candidates/*.jsonl
attr observability stage3-observability-v2 && confirmed observability
attr contracts     stage3-contracts-v2     && confirmed contracts
attr resilience    stage3-resilience-v2    && confirmed resilience
{
  pscore observability distributed-tracing
  pscore contracts     event-schema-versioning
  pscore resilience    saga
  pscore resilience    health-checks
} > $OUT/scores.txt
report

added_setup spring-kafka-microservices-app 5b747e44ccc0992556e1e14432957a18514455fd
uv run tc-rules-observability --repo $REPO --repo-name $NAME --commit $SHA \
  --out $OUT/candidates/observability-all.jsonl
uv run tc-rules-resilience --repo $REPO --repo-name $NAME --commit $SHA --held-out \
  --out $OUT/candidates/resilience-all.jsonl
keep observability structured-logging
keep resilience    circuit-breaker-retry
wc -l $OUT/candidates/*.jsonl
attr observability stage3-observability-v2 && confirmed observability
attr resilience    stage3-resilience-v2    && confirmed resilience
{
  pscore observability structured-logging
  pscore resilience    circuit-breaker-retry
} > $OUT/scores.txt
report

added_setup spring-cloud-demo 736c72a9f72e6132478c78127413ecca2486aff6
uv run python -m tc_detector.rules.abstraction.externalised_config $REPO --repo-name $NAME \
  --commit $SHA > $OUT/candidates/abstraction-all.jsonl
keep abstraction externalised-config
wc -l $OUT/candidates/*.jsonl
attr abstraction stage3-abstraction-v2 && confirmed abstraction
{
  pscore abstraction externalised-config
} > $OUT/scores.txt
report
```

Report these the way section 7 says, with one more rule: give each added repo's numbers per
pattern, next to the course repo's, and say which patterns that repo was labelled for. A pattern
with 0 positive labels there is a precision result only, as in section 7. Commit
`results/heldout/<name>/` for all three repos as it is. The `*-all.jsonl` files stay in, so anyone
can see what `keep` dropped.

## 9. Afterwards

- #48 can (re-)land. Neil then runs "context vs no context" on the dev set as its own experiment.
- Any rule or prompt change that the test results suggest is written down as future work.
  It is never a re-run of this file.
