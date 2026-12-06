# Observability: dev-set experiments (2026-12-01)

Owner: A (Vatsalya). Patterns `distributed-tracing`, `structured-logging`, `custom-metrics`.
Prompt `stage3-observability-v2` (frozen; branch `vatsalya/s2-observability-prompt` @ 919db64),
`--no-fallbacks`, no ADR fields, effort `medium`. PetClinic @
`e8b747ab522721076cacb5cf688eb8a54ba8c5c9`, plus 6 hand-made negatives. Nothing was run on
the course repo.

Total spend: **$0.052908** for Experiments 1 and 3-5 (70 API calls), plus $0.006681 for the
v1/v2 prompt comparison in `prompts-v1-vs-v2/` (28 API calls), plus $0.020784 for
Experiment 2 on 2026-12-04 (225 API calls): **$0.080373** in all.

## Inputs (`candidates/`)

| File | What | Made by |
|---|---|---|
| `petclinic.jsonl` | 8 candidates: 5 distributed-tracing + 3 custom-metrics (+0 structured-logging) | `tc-rules-observability` from branch `vatsalya/s2-custom-metrics` @ c64180e |
| `negatives.jsonl` | 6 hand-made wrong candidates, one per GUIDELINES.md "doesn't count" case: the Prometheus registry alone, the Zipkin server in docker-compose, context-propagation alone, `commonTags` (`MetricConfig.java` 13-16), the `TimedAspect` bean (18-21), the default `logback-spring.xml`. Repo name `observability-negatives`, so no label can match them | built with `Candidate.create` from PetClinic source at the pinned commit; not rule output |

## Results

| # | Experiment | Result | Cost |
|---|---|---|---|
| 1 | Rules only vs. rules + Claude (Haiku) | PetClinic: both arms P 1.00 / R 1.00 for `distributed-tracing` (5/5) and `custom-metrics` (3/3); `structured-logging` has no candidates and no labels. Claude confirmed 8/8, so on real rule output the two arms are identical. It rejected 6/6 negatives | $0 (served from the cache of the 2026-12-01 v2 run, which cost $0.002392) |
| 2 | Everything to Claude vs. rules prefilter (run 2026-12-04 with `tc-find`, #50) | `find-v1`, Haiku, `--group per-pattern`, all 75 scanned files: 225 calls. P **0.80** / R 1.00 (8/10): `distributed-tracing` 1.00 / 1.00 (5/5), `custom-metrics` 0.60 / 1.00 (3 TP + 2 FP: `MetricConfig.java` 13-21 in customers and visits, the `commonTags` + `TimedAspect` edge cases). No misses; `structured-logging` 0 findings. Rules prefilter: 8 calls, $0.0016, P 1.00 / R 1.00 | $0.020784 |
| 3 | Haiku vs. Sonnet, same 14 | Both confirmed 8/8 and rejected 6/6; **verdict agreement 14/14**, same category 14/14. Sonnet's confidence was one point higher on 4 candidates (2 real, 2 negatives) and equal on the rest. Sonnet costs ~18× more per candidate ($0.003137 vs $0.000171) | Sonnet $0.043915 |
| 4 | Caching | Re-run of all 28 (Haiku + Sonnet): 28/28 cache hits, **0 new tokens, $0 spent, $0.046307 saved**. Anthropic's prompt cache also saved $0.002264 (Haiku, 49%) and $0.047843 (Sonnet, 52%) on the first runs. Batch API: not run, the wrapper has no batch path | $0 |
| 5 | Consistency, Haiku × 5 repeats | 70 runs, **no verdict flips**: same verdict 100% (`distributed-tracing` 40/40, `custom-metrics` 25/25, `structured-logging` 5/5, real and negative candidates together). Confidence moved by one point on 4 candidates, e.g. `customers-service` tracing [3,4,4,4,4] | $0.008993 |

`eval.report`'s PetClinic recall row (0.24, 8/33) divides by all 33 PetClinic labels, for
every owner's patterns. For these patterns it is 8/8 (see `exp1-rules-vs-claude/scores.txt`).

## Files

- `prompts-v1-vs-v2/`: the prompt comparison that froze v2: verdicts and cost logs for both versions, confirmed-only files, `labels-observability.json`, `cache-rerun/`
- `exp2-everything/`: `tc-find` candidates and their findings with Claude's evidence (`candidates-haiku-per-pattern*.jsonl`), `scores.txt` (rules only, rules + Claude, and everything to Claude, in #55's layout), `cost_log.jsonl` (225 API calls + 225 cache hits from running in steps of 25/50/75 files)
- `exp1-rules-vs-claude/`: Haiku verdicts, the confirmed-only candidate files, `scores.txt` (eval.score, both arms), `report.md` (eval.report), `cost_log.jsonl` (all cache hits)
- `exp3-models/`: Sonnet and Haiku verdicts and confirmed files, `scores-sonnet.txt`, `report.md` (one table per model; Haiku's from its first paid run), `cost_log-sonnet.jsonl`
- `exp4-cache/`: re-run verdicts, `cost_log.jsonl` (all cache hits), `report.md`
- `exp5-consistency/`: 5 repeats per candidate, `cost_log.jsonl`, `report.md`, `consistency.txt` (per-candidate verdicts and confidence)
