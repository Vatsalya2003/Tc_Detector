# Contracts prompts: v1 vs v2 (development set)

Run on 2026-12-01 against PetClinic at `e8b747a` only, with `claude-haiku-5-5`, effort `medium`
and `--no-fallbacks`. Inputs: `../candidates/` (17 real `immutable-data-contracts` candidates and
8 hand-made negatives). Total cost: **$0.0142** for 50 calls.

## Result

**Re-scored 2026-12-06:** after the #77 tie-break, genai-service `VisitDetails` is not credit, so there
are 16 labels. v1: 12 real confirmed, precision 0.86, recall 0.75. v2: 13, precision 0.93, recall
0.81. v2 still wins the freeze rule. The table below is the 2026-12-01 result on 17.

Scored against the 17 `immutable-data-contracts` labels in `ground_truth/petclinic.json`.
Precision also counts the 8 negatives as candidates.

| | Real confirmed (of 17) | Negatives rejected (of 8) | Precision | Recall | Mean confidence | Cost |
|---|---|---|---|---|---|---|
| Rules only | 17 | n/a | 1.00 (17/17) | 1.00 | n/a | $0 |
| Rules + v1 | 13 | 7 | 0.93 (13/14) | 0.76 | 2.29 | $0.0068 |
| Rules + v2 | 14 | 8 | 1.00 (14/14) | 0.82 | 2.76 | $0.0074 |

**v2 is frozen** for the held-out run. The freeze rule was set before running, in
`src/tc_detector/llm/prompts.py`: more real candidates confirmed wins (14 > 13).

## What this shows

- **v2's guidance fixes v1's mistakes on the negatives.** v1 accepted the request/response
  `owners.proto` as event-schema credit and gave 2 negatives categories outside contracts.
  v2 rejected all 8, at confidence 4-5, citing the guideline's reason each time.
- **Claude lowers recall on PetClinic.** The rule already finds all 17 labelled DTOs with no
  false positives, so every rejection is a miss. v2 rejects 3: customers-service `PetRequest`,
  and genai-service `PetclinicTools` and `Vet`, all as "used only inside one service". Their
  snippets' wire evidence names files in the same service (e.g. `AIDataProvider.java`), not the
  HTTP call that sends the type to another service. A clearer wire line in the rule's snippet
  would likely fix this. It's left as is because rules and prompts are frozen for the held-out run.
- **v1 and v2 rejected different real candidates** (v1: genai `OwnerDetails`, `PetDetails`,
  `PetRequest`, visits `VisitResource`). These verdicts sit at confidence 2, close to the line,
  so the consistency experiment (5 repeats) is worth running before drawing conclusions.
- **Optimistic:** the v2 guidance, the negatives and the labels all come from GUIDELINES.md.
  `versioned-api` and `event-schema-versioning` have no real PetClinic candidates. ecommerce-app
  (PR 45) gives them some once it is labelled.

## Files

- `verdicts-{v1,v2}-{petclinic,negatives}.jsonl`: Claude's verdicts
- `confirmed-{v1,v2}-petclinic.jsonl`: the real candidates Claude said yes to
- `cost_log-{v1,v2}.jsonl`: tokens and cost per call

## Re-run

From the repo root, with `ANTHROPIC_API_KEY` in `.env`. Responses are cached in `.tc_cache`,
so a re-run costs $0.

```bash
R=targets/spring-petclinic-microservices
O=results/contracts/dev/prompts-v1-vs-v2
for v in v1 v2; do for set in petclinic negatives; do
  uv run tc-attribute results/contracts/dev/candidates/$set.jsonl --repo $R \
    --model claude-haiku-5-5 --effort medium --no-fallbacks \
    --prompt-version stage3-contracts-$v --cost-log $O/cost_log-$v.jsonl \
    --out $O/verdicts-$v-$set.jsonl
done; done
```
