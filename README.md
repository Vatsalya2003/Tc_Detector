# TC Detector

Finds candidate Technical Credit (TC) in Java microservice repos: rules emit
candidates, Claude confirms or rejects each one, and everything is scored
against hand-made labels. CS6510, Fall 2026.

> See `CLAUDE.md` for the pipeline, owners and conventions.

## Setup

```bash
uv sync                                  # installs dependencies into .venv
uv run python scripts/clone_targets.py   # every repo in targets.yaml, at its pinned commit
cp .env.example .env                     # then paste the API key you got by direct message
uv run python scripts/check_api_key.py
uv run pytest                            # offline: no key, no cost
```

## Run it

Run these from the repo root (rule commands look up targets/ relative to it).
On the dev repo. The rules are free; only `tc-attribute` and `tc-find` call Claude.
For a target with a `path:` in `targets.yaml`, also pass `--repo-name` and `--commit`
(see `docs/heldout-run.md`).

```bash
R=targets/spring-petclinic-microservices
O=results/scratch

# 1. Scan: services and files -> $O/inventory.json (--out must be outside the repo)
uv run tc-detect scan --repo $R --out $O

# 2. Rules -> candidates, one JSON object per line
uv run tc-rules-observability --repo $R --out $O/observability.jsonl  # tracing, logging, metrics
uv run tc-rules-resilience --repo $R --out $O/resilience.jsonl        # circuit_breaker, health_checks, saga
for r in immutable_data_contracts versioned_api event_schema_versioning; do
  uv run python -m tc_detector.rules.contracts.$r $R
done > $O/contracts.jsonl
for r in gateway externalised_config feature_flags; do
  uv run python -m tc_detector.rules.abstraction.$r $R
done > $O/abstraction.jsonl

# 3. Claude confirms or rejects each candidate, with the area's frozen prompt
uv run tc-attribute $O/resilience.jsonl --repo $R --prompt-version stage3-resilience-v2 \
  --model claude-haiku-5-5 --no-fallbacks --out $O/verdicts-resilience.jsonl

# Experiment 2: every scanned file to Claude, no rules first (--dry-run: estimate only)
uv run tc-find --repo $R --patterns resilience --group per-pattern --dry-run

# 4. Score against the labels, and report accuracy + cost
uv run python -m tc_detector.eval.score --candidates $O/resilience.jsonl \
  --labels ground_truth/petclinic.json --category automation
uv run python -m tc_detector.eval.report --cost-log results/cost_log.jsonl
```

`tc-attribute` flags:

| Flag | Default | Purpose |
|---|---|---|
| `--repo DIR` | none | Target checkout, for the snippet's context and git history |
| `--prompt-version` | `stage3-v1` | Each area's frozen prompt is `stage3-<area>-v2` (`docs/prompt-log.md`) |
| `--model` | `claude-sonnet-5-5` | `claude-haiku-5-5` for the smaller model |
| `--effort` | `medium` | Thinking depth; thinking bills as output tokens |
| `--no-fallbacks` | off | No server-side refusal fallback; every dev and held-out run uses it |
| `--repeats N` | 1 | Consistency experiment: N real calls per candidate |
| `--adr` | off | Second call for the ADR fields, confirmed TC only. Off in every experiment |
| `--no-cache` | off | Always call the API |
| `--cache-dir` | `.tc_cache` | Response cache: a repeat run costs $0 |
| `--cost-log` | `results/cost_log.jsonl` | Every call, cache hits included (tokens, dollars, `saved_usd`) |
| `--out FILE` | stdout | Append verdicts as JSON Lines (format: `docs/contracts/claude-verdict.md`) |
| `--dry-run` | off | Print the prompt; no API call |

- `tc-find` writes candidates to `--out` (score them like rule output) and Claude's evidence
  to `<out>.findings.jsonl`. `--group together|per-pattern`, `--limit N` files.
- `python -m tc_detector.eval.agreement sample | merge | kappa`: the 20% agreement sample
  between two labellers (`ground_truth/GUIDELINES.md`).

## Where the results are

- `docs/results-{abstraction,contracts,observability,resilience}.md`: dev-set results per area.
- `docs/heldout-run.md`: the one scored run on the held-out repos.
- What each resilience rule detects: `docs/patterns/resilience.md`.
