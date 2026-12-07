# Context vs no context (development set)

Owner: Neil (Claude wrapper). The experiment promised on #48 and #57: does filling in the
service's role, its consumers and its git history (#48, re-landed in #90) change Claude's
verdicts? Run on 2026-12-06, after the held-out run, on the **development set only**: PetClinic
at `e8b747a` plus each area's hand-made negatives. The held-out set was not re-run and never
will be.

Same set-up as every area's Experiment 1, so the only difference is the context: each area's
frozen v2 prompt, `claude-haiku-5-5`, effort `medium`, `--no-fallbacks`, `--repo` PetClinic.
The "no context" side is each area's existing Experiment 1 verdicts
(`results/<area>/dev/exp1-rules-vs-claude/`), where role, consumers and history were "unknown".
The synthetic fixtures (abstraction, saga) were left out: their callers and git history mean
nothing. Total cost: **$0.0373** (151 calls, 21 of them cache hits: candidates whose context
was "unknown" anyway, e.g. negatives naming services PetClinic doesn't have).

## Result

| Area | Candidates | Verdicts that changed | Precision / recall, no context | With context |
|---|---|---|---|---|
| abstraction | 8 | 0 | 1.00 / 1.00 | 1.00 / 1.00 |
| observability | 8 + 6 negatives | 0 | 1.00 / 1.00; 6/6 negatives rejected | same |
| contracts | 17 + 8 negatives | **2, both to the right answer** | 0.93 / **0.81** | 0.94 / **0.94** |
| resilience | 9 + 10 negatives | 0 | 1.00 / 1.00; 10/10 negatives rejected | same |

PetClinic scores against the current `ground_truth/petclinic.json` (16 `immutable-data-contracts`
labels since #77). Every negative was still rejected in every area.

**Contracts, 5 repeats each** (no context: `results/contracts/dev/exp5-consistency/`):

| DTO | Label | "yes" out of 5, no context | With context |
|---|---|---|---|
| customers-service `PetRequest` | true | 2 | **5** |
| customers-service `OwnerRequest` | true | 4 | **5** |
| genai-service `Vet` | true | 4 | **5** |
| genai-service `PetclinicTools` | true | 0 | 0 |

All 17 × 5: 75/85 "yes" answers without context, 80/85 with; majority-yes 15/17 → 16/17.

## What this shows

- **Context fixes the contracts gap Haiku had.** Without it, Claude rejected real DTOs as "used
  by a controller in a single service, not evidence of a cross-service contract". With it, the
  prompt says e.g. "Downstream consumers: 2 (api-gateway, genai-service)", which is the
  cross-service evidence the rule's snippet doesn't show. Recall goes 0.81 → 0.94, and the
  unstable answers become stable (`PetRequest` 2/5 → 5/5). This is the gap `docs/results-contracts.md`
  suggested "a clearer wire line in the snippet" would fix.
- **Nothing else moved.** Abstraction, observability and resilience gave the same verdicts; the
  only other change is confidence moving on 11 of the 66 single-run answers (by one point on
  10, two points on 1; 6 down, 5 up).
- **No downside seen:** no new false positives, every negative still rejected, and cost per
  call about the same ($0.00024 with context, about $0.0002 before; the context is a few lines).
- **Still missed:** `PetclinicTools` (0/5 either way).

## Caveats

- **Dev set only, one model.** Haiku had the contracts instability; Sonnet (the held-out model)
  already kept all 17 without context, so the gain there may be smaller.
- **Optimistic, like every dev number:** guidance, negatives and labels share one guideline.
- **Consumers are HTTP callers found in this repo only**, and #48 says so in the prompt when
  messaging is involved. On event-driven repos this context is weaker.

## Files

- `<area>/verdicts-context-{petclinic,negatives}.jsonl`: verdicts with context
- `<area>/confirmed-context-petclinic.jsonl`: the PetClinic candidates Claude said yes to
- `contracts/verdicts-context-x5-petclinic.jsonl`: contracts, 5 repeats with context
- `cost_log.jsonl`: every call

## Re-run

From the repo root on a branch with #48 (#90), with `ANTHROPIC_API_KEY` in `.env`. Responses
are cached in `.tc_cache`, so a re-run costs $0.

```bash
O=results/llm/dev/context-vs-no-context
for a in abstraction observability contracts resilience; do for s in petclinic negatives; do
  f=results/$a/dev/candidates/$s.jsonl; [ -f $f ] || continue
  uv run tc-attribute $f --repo targets/spring-petclinic-microservices \
    --model claude-haiku-5-5 --effort medium --no-fallbacks \
    --prompt-version stage3-$a-v2 --cost-log $O/cost_log.jsonl --out $O/$a/verdicts-context-$s.jsonl
done; done
uv run tc-attribute results/contracts/dev/candidates/petclinic.jsonl --repo targets/spring-petclinic-microservices \
  --model claude-haiku-5-5 --effort medium --no-fallbacks --prompt-version stage3-contracts-v2 \
  --repeats 5 --cost-log $O/cost_log.jsonl --out $O/contracts/verdicts-context-x5-petclinic.jsonl
```
