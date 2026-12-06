# TC Detector

Python 3.11 CLI (`tc-detect` and friends) that finds **Technical Credit (TC)** candidates in Java microservice repos.
TC is the opposite of technical debt: design decisions that make future change cheap (e.g. one gateway
wrapping a vendor API, so switching vendors touches one place). We find **candidates with evidence**, never proven credit.

## Pipeline
1 **Scan** services/files → 2 **Rules** (12 detectors, one shared candidate format) → 3 **Claude** confirms/rejects →
4 **Evaluate** against human labels (precision/recall) → 5 **Report** accuracy + cost per repo

The candidate format is **frozen as of Nov 11**: changing it breaks every rule, the LLM wrapper and
evaluation, so **get team agreement first**.

## Team / ownership (CS6510, 4 people)
| Person   | Owns |
|----------|------|
| Vatsalya | Observability rules (tracing, correlation-ID logging, custom metrics), scanner, candidate format |
| Abhi     | Contracts rules, evaluation |
| Neil     | Resilience rules, Claude wrapper (`llm/`) |
| Karan    | Abstraction/config rules, ground-truth labels, pinned repos, CI |

## Targets (`targets.yaml`, pinned commits)
- **Dev:** PetClinic Microservices, `ecommerce-app` (Avro schemas, OpenAPI specs); PetClinic's config repo is read at runtime only.
- **Held-out** (role `test`, **scored once after Dec 1**; never tune on it): Abhi's CS6510 checkout system, plus
  `distributed-transactions-kafka`, `spring-kafka-microservices-app` and `spring-cloud-demo`, each labelled and scored
  only for the patterns listed in `targets.yaml`. Runbook: `docs/heldout-run.md`.

## Rules folders (by owner) → categories (from each pattern)
| Folder (owner) | Categories its rules emit |
|---|---|
| `observability/` (Vatsalya) | `observability` |
| `contracts/` (Abhi) | `api-stability`, `modularity` |
| `resilience/` (Neil) | `automation`, `modularity` |
| `abstraction/` (Karan) | `abstraction`, `configurability` |

## Layout
```
src/tc_detector/
  contracts/            shared candidate and label formats; read in this order:
    enums.py            Unit and Category (allowed values)
    ids.py              build_id(), naming regexes, snippet size limit
    checks.py           candidate validation rules, one function per topic
    candidate.py        Candidate dataclass, create(), save/load (JSON)
    label.py            Label dataclass, load_labels()/save_labels()
    label_checks.py     label validation rules
  scanner/              repo inventory
  rules/<owner-area>/   observability, contracts, resilience, abstraction
  llm/                  Claude wrapper (tc-attribute) and tc-find (Experiment 2: every file to Claude)
  eval/                 score, report, agreement (kappa) against labels
  targets.py            folder -> its targets.yaml entry (repo name, pinned commit)
  cli.py                tc-detect (scan)
schemas/                JSON Schemas
tests/                  mirrors src/
ground_truth/           labels, one JSON file per repo, plus <repo>-agreement.json worksheets;
                        GUIDELINES.md (how to label), LABEL_FORMAT.md, LABELLING_LOG.md
results/                run outputs, results/<area>/dev/
docs/                   results-<area>.md, prompt-log.md, heldout-run.md, experiments-abstraction.md, contracts/, patterns/
scripts/, examples/     clone_targets.py, check_api_key.py; demo-candidate.json
.github/workflows/ci.yml  ruff check + pytest on every PR and push to main
targets.yaml            pinned target repos
```

## Commands
`uv sync` (install) · `uv run pytest` (test) · `uv run ruff check .` (lint) · `uv run ruff format .` (format)
Entry points: `tc-detect scan`, `tc-rules-observability`, `tc-rules-resilience`, `tc-attribute`, `tc-find`;
contracts/abstraction rules run as `python -m tc_detector.rules.<area>.<rule>`. Examples: `README.md`.

## Conventions
- Every rule returns `list[Candidate]`; `rule_id` starts with the category (`observability-distributed-tracing-01`).
- Keep `snippet` short (max 2000 chars). It is sent to Claude and drives cost.
- Never commit API keys; use `.env` (see `.env.example`).
