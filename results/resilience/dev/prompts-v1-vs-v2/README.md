# Resilience prompts: v1 vs v2 (development set)

Run on 2026-12-05 against PetClinic at `e8b747a` and the saga fixture only, with
`claude-haiku-5-5`, effort `medium` and `--no-fallbacks`, on `main` with #48 reverted (#57),
so role, consumers and git history are "unknown" as in every other area's dev runs. Inputs:
`../candidates/` (9 PetClinic candidates, 3 saga fixture candidates, 10 hand-made negatives).
Total cost: **$0.0097** for 44 calls.

## Result

PetClinic scored against the 9 resilience labels in `ground_truth/petclinic.json`; the saga
fixture against its owner-written `labels.json`. Precision also counts the negatives as
candidates.

| | PetClinic confirmed (of 9) | Fixture confirmed (of 3) | Negatives rejected (of 10) | Precision | Recall | Mean confidence | Cost |
|---|---|---|---|---|---|---|---|
| Rules only | 9 | 3 | n/a | 1.00 (9/9) | 1.00 | n/a | $0 |
| Rules + v1 | 9 | 3 | 7 | 0.75 (9/12) | 1.00 | 2.92 | $0.0049 |
| Rules + v2 | 9 | 3 | 10 | 1.00 (9/9) | 1.00 | 3.83 | $0.0048 |

**v2 is frozen** for the held-out run. The freeze rule was set before running, in
`src/tc_detector/llm/prompts.py`: more real candidates confirmed wins; tied at 12/12, so more
negatives rejected decides it (10 > 7).

## What this shows

- **v2's "NOT credit" list fixes v1's mistakes.** v1 accepted genai-service's unused
  resilience4j dependency, config-server's root docker-compose health check and the
  choreography participant `warehouse-service`. v2 rejected all 10 at confidence 4-5,
  naming the guideline's reason and its list item each time.
- **Claude changes nothing on PetClinic.** The rules already score 1.00 / 1.00, and both
  prompts confirm all 9, so adding Claude only costs money there. The negatives show what it
  would catch if a rule made those mistakes. These are the same kinds of false positive
  Experiment 2 (`../exp2-everything-to-claude/`) produced without rules.
- **v2 is more confident and slightly cheaper:** mean confidence 3.83 vs 2.92 on real
  candidates, 322 vs 373 output tokens, and the longer system prompt is read from cache.
- **Optimistic:** the v2 guidance, the negatives and the labels all come from GUIDELINES.md;
  every real candidate is a true positive; and `saga` has only the owner-written fixture.

## Files

- `verdicts-{v1,v2}-{petclinic,saga-fixture,negatives}.jsonl`: Claude's verdicts
- `confirmed-{v1,v2}-*.jsonl`: the candidates Claude said yes to
- `cost_log-{v1,v2}.jsonl`: tokens and cost per call
- `scores.txt`: scorer output

## Re-run

From the repo root, with `ANTHROPIC_API_KEY` in `.env`. Responses are cached in `.tc_cache`,
so a re-run costs $0.

```bash
C=results/resilience/dev/candidates
O=results/resilience/dev/prompts-v1-vs-v2
for v in v1 v2; do for set in petclinic negatives saga-fixture; do
  R=targets/spring-petclinic-microservices
  [ $set = saga-fixture ] && R=tests/fixtures/saga_repo
  uv run tc-attribute $C/$set.jsonl --repo $R \
    --model claude-haiku-5-5 --effort medium --no-fallbacks \
    --prompt-version stage3-resilience-$v --cost-log $O/cost_log-$v.jsonl \
    --out $O/verdicts-$v-$set.jsonl
done; done
```
