# Held-out run, 2026-12-06

The one scored run on the test set (`docs/heldout-run.md`), run by B (Abhi) on `main` at `92285d3`,
with section 8's `spring-cloud-demo` block from #82. Model `claude-sonnet-5-5` (#49), effort
`medium`, `--no-fallbacks`, frozen v2 prompts. Fresh worktree, so no cached verdicts.

- **Pre-flight:** the #48 check printed 0; `check_api_key.py` passed; all 4 test repos at their pinned commits.
- **Order:** every rule step (sections 3 and 8) ran first, so the section 5 cost check saw all 33
  candidates before any Claude call. 33 is under the 150 limit.
- **Cost:** 33 Claude calls, all new, **$0.1192** in total: course repo $0.0634 (18),
  `distributed-transactions-kafka` $0.0334 (8), `spring-kafka-microservices-app` $0.0224 (7),
  `spring-cloud-demo` $0 (0 candidates).
- **`spring-cloud-demo/report.md` is missing on purpose:** with 0 candidates nothing went to Claude,
  so there is no cost log, and `eval.report` stopped on the missing file (the case section 4 of the
  runbook warns about). Its `scores.txt` is complete.
- Nothing was changed or re-run because of the results.

Scores: `scores.txt` in each folder; per-repo reports in `report.md`.
