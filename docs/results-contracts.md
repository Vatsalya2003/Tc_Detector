# Results: contracts (dev set)

Owner: B (Abhi). Patterns: `immutable-data-contracts` and `versioned-api` (api-stability), and
`event-schema-versioning` (modularity). Run on 2026-12-01 on the **development set only**: PetClinic
at `e8b747a`, plus 8 hand-made wrong candidates. The held-out course repo is scored once, after the
Dec 1 freeze.

Claude prompt: `stage3-contracts-v2`, frozen after the v1/v2 comparison in `docs/prompt-log.md`
(`results/contracts/dev/prompts-v1-vs-v2/`). Raw outputs: `results/contracts/dev/`. Total cost of
everything below, including the prompt comparison: **$0.15**.

## In one paragraph

PetClinic only exercises `immutable-data-contracts`: it has no API specs or event schemas, so the
other two rules find nothing there. The rule found all 17 labelled DTOs with no false finds.
Adding Claude on Haiku dropped 3 of them (recall 0.82). Sonnet kept all 17, so on this data the
bigger model is the one that doesn't cost recall. Sending every file to Claude with no rule
(Experiment 2) also found all 17, plus one wrong file, for about 2.6× the cost of rules + Claude. Both models turned down all 8 hand-made wrong
candidates. Haiku is unstable on exactly the borderline DTOs: asked 5 times, it changed its
answer on 3 of the 17. Re-running anything cost nothing, because of the response cache.

## What we found

**1. Rules only vs. rules + Claude** (`exp1-rules-vs-claude/`). Rules only: precision 1.00 and
recall 1.00 (17/17). Rules + Claude (Haiku): precision 1.00, recall **0.82** (14/17). Claude rejected
customers-service `PetRequest`, and genai-service `PetclinicTools` and `Vet`, all as "used only
inside one service". The snippets' wire evidence names files in the same service (e.g.
`AIDataProvider.java`), not the HTTP call that sends the type to another service. On the 8 wrong
candidates Claude said no every time, citing the guideline's reason, so it would catch those mistakes
if a rule made them. On PetClinic it never had the chance: the rule made none.

**2. Everything to Claude vs. rules first** (`exp2-everything-to-claude/`). Run with Neil's
`tc-find` (#50, `find-v1`): all 75 scanned PetClinic files, one Haiku call per file, with the
three contracts patterns' one-line "What it is" definitions together and no rule first.

| | Candidates | Precision | Recall | Claude calls | Cost |
|---|---|---|---|---|---|
| Rules only | 17 | 1.00 | 1.00 | 0 | $0 |
| Rules + Claude (Haiku, v2) | 14 | 1.00 | 0.82 | 17 | $0.0060 |
| Everything to Claude (Haiku, find-v1) | 18 | 0.94 | **1.00** | 75 | $0.0155 |

- It found the **same 17 DTO files** as the rule, so recall was 1.00. Unlike rules + Claude, it
  didn't throw any away.
- **1 false positive:** customers-service `PetResource.java`, the controller that *receives*
  `PetRequest`. That's the right type in the wrong file: the file-unit label sits on
  `PetRequest.java`, which it also found.
- It flagged no `versioned-api` or `event-schema-versioning` file, which is right: PetClinic has
  none.
- About **2.6× the cost** of rules + Claude ($0.0155 for 75 calls vs $0.0060 for 17), and still
  cheap at this size.
- **Not a like-for-like prompt comparison.** `find-v1` gets only the one-line definitions, while
  `stage3-contracts-v2` gets the full guidance and the "What is NOT credit" step. The v2 guidance
  ("records used only inside one service are not credit") is what made Haiku reject 3 real DTOs in
  Experiment 1.

**3. Small vs. mid-size model** (`claude-haiku-5-5` vs `claude-sonnet-5-5`, `exp3-models/`).

| | Real confirmed (of 17) | Negatives rejected (of 8) | Precision | Recall | Mean confidence | Cost per candidate |
|---|---|---|---|---|---|---|
| Haiku | 14 | 8 | 1.00 | 0.82 | 2.76 / 4.50 | ~$0.0003 |
| Sonnet | 17 | 8 | 1.00 | 1.00 | 3.00 / 4.88 | ~$0.0036 |

(Mean confidence is on real / negative candidates.) The two models agreed on 22 of 25 verdicts and
on every category. The 3 disagreements are Haiku's 3 rejections. Sonnet is about **12× the cost**
($0.089 vs $0.0074 for 25 calls). Unlike observability and abstraction, where both models agreed
on everything, **here the cheaper model is not enough**: it costs 3 of 17 true finds.

**4. Caching** (`exp4-cache/`). Re-running all 50 calls (both models) used 0 new tokens and cost
$0, saving $0.096. The Batch API wasn't tried: the wrapper has no way to use it.

**5. Consistency** (`exp5-consistency/`, Haiku, 5 answers per candidate, 125 answers).
- Wrong candidates: the answer never changed (no on all 40). The category moved on 1:
  `owners.proto` came back as modularity 3 times and api-stability 2 times.
- Real candidates: the yes/no answer changed on **3 of 17**:

| Candidate | Yes out of 5 | Frozen run said |
|---|---|---|
| customers-service `OwnerRequest` | 4 | yes |
| customers-service `PetRequest` | 2 | no |
| genai-service `Vet` | 4 | no |
| genai-service `PetclinicTools` | 0 | no |

  So the frozen run's "no" on `Vet` was a minority answer. Taking the majority of 5 answers would
  confirm 15 of 17. `PetclinicTools` is the one consistent miss. Its DTO is a record nested in a
  tools class (`PetclinicTools.OwnerRequest`), which may be why Claude never sees it as a wire type.

## Known gaps

- **Only one pattern has real data.** `versioned-api` and `event-schema-versioning` were tested
  only by the rules' synthetic tests and 5 hand-made negatives. Their accuracy on real code is
  unknown. ecommerce-app (#45) has 3 OpenAPI specs and 13 Avro schemas, and gives them real
  candidates once it is labelled.
- **The wrong candidates are hand-made.** The rule made no wrong candidate on PetClinic, so the 8
  negatives were written from GUIDELINES.md's "doesn't count" cases. They show the prompt can
  reject those cases, not how often a rule makes them.
- **Weak wire evidence in the snippet.** All of Haiku's misses come down to the same thing: the
  snippet doesn't show the call that sends the DTO to another service. Fixing that is a rule
  change, held until after the held-out run.
- **Context is thin.** Role and consumers are "unknown" in every prompt (wrapper limitation; owner
  Neil).
- **Dev numbers are optimistic.** The rule, the v2 prompt, the negatives and the labels all follow
  the same guideline, PetClinic has one pattern's worth of instances, and every real candidate was
  a true positive.

## Open decision: which model for the held-out run

The other categories freeze Haiku. For contracts, Sonnet kept all 17 true finds where Haiku
dropped 3, for about $0.0036 per candidate instead of $0.0003. With about 11 to 20 contracts
candidates expected on the held-out repo, Sonnet would cost under $0.10. This is a team decision
(one model for every category, or per category), and it has to be made before the held-out run.
The prompt stays `stage3-contracts-v2` either way.

## Re-run

From the repo root, with `ANTHROPIC_API_KEY` in `.env`. Everything is cached in `.tc_cache`, so a
re-run on the same machine costs $0.

```bash
R=targets/spring-petclinic-microservices
D=results/contracts/dev
attr() {  # attr <set> <model> <cost-log> <verdicts-out> [extra flags]
  uv run tc-attribute $D/candidates/$1.jsonl --repo $R --model "$2" --effort medium \
    --no-fallbacks --prompt-version stage3-contracts-v2 --cost-log "$3" --out "$4" "${@:5}"
}
for s in petclinic negatives; do
  attr $s claude-haiku-5-5  $D/exp1-rules-vs-claude/cost_log.jsonl $D/exp1-rules-vs-claude/verdicts-haiku-$s.jsonl
  attr $s claude-sonnet-5-5 $D/exp3-models/cost_log-sonnet.jsonl  $D/exp3-models/verdicts-sonnet-$s.jsonl
  attr $s claude-haiku-5-5  $D/exp5-consistency/cost_log.jsonl    $D/exp5-consistency/verdicts-haiku-x5-$s.jsonl --repeats 5
done
```

Experiment 2 needs `tc-find` (#50):

```bash
uv run tc-find --repo $R --patterns contracts --group together --model claude-haiku-5-5 \
  --effort medium --no-fallbacks --cost-log $D/exp2-everything-to-claude/cost_log.jsonl \
  --out $D/exp2-everything-to-claude/candidates-haiku.jsonl
```

Scores: `exp1-rules-vs-claude/scores.txt`, `exp2-everything-to-claude/scores.txt` and
`exp3-models/scores-sonnet.txt`, scored against the api-stability and modularity labels only.
Consistency: `exp5-consistency/consistency.txt`.
