# Results: observability (dev set)

Owner: A (Vatsalya). Patterns: `distributed-tracing`, `structured-logging` and
`custom-metrics` (all observability). Run on 2026-12-01 on the **development set only**:
PetClinic at `e8b747a`, plus 6 hand-made wrong candidates. The held-out course repo is
scored once, after the Dec 1 freeze.

Claude prompt: `stage3-observability-v2`, frozen after the v1/v2 comparison in
`docs/prompt-log.md`. Raw outputs: `results/observability/dev/`.
Total cost of everything below, the prompt comparison included: **$0.06**.

## In one paragraph

The rules found every labelled instance in PetClinic (5 services with a tracing dependency,
3 `@Timed` annotations) and made no false finds. Claude agreed with all of them, so adding
Claude changed nothing on this data. It also turned down all 6 hand-made wrong candidates,
such as the Prometheus registry or the `TimedAspect` bean. The small and mid-size models
gave the same answers, and the small one was about 18 times cheaper. Running the same input
again cost nothing, because of the response cache. Asking the same question five times
always gave the same yes/no answer. These numbers look perfect, but they are
**optimistic**; the gaps below explain why.

## What we found

**1. Rules only vs. rules + Claude.** On PetClinic both score precision 1.00 and recall
1.00 for `distributed-tracing` (5/5) and `custom-metrics` (3/3). `structured-logging` has
nothing to score: PetClinic has no correlation-ID setup, so there are no candidates and no
labels. Claude confirmed all 8 candidates, so it removed nothing. On the 6 wrong candidates
it said no every time, citing the guideline's reason, so it would catch those mistakes if
a rule made them.

**2. Everything to Claude vs. rules first.** Not run: **blocked on wrapper input path**.
The wrapper only accepts rule candidates, so it can't be sent "every service" or "every
file". Even with such a path, the 2000-character snippet limit would cut short all 8
services and 15 of the 53 Java files, and Claude's verdict has no line fields, so
`custom-metrics` (matched by line range) couldn't be scored. Estimate for PetClinic: 128
calls (8 services, plus 67 files for `structured-logging`, plus 53 Java files for
`custom-metrics`), about **$0.022 on Haiku or $0.40 on Sonnet**, compared with 8 calls
after the rules.

**3. Small vs. mid-size model** (`claude-haiku-5-5` vs `claude-sonnet-5-5`). Both
confirmed 8/8, rejected 6/6, and agreed on every verdict and category. Sonnet's confidence
was one point higher on 4 of the 14 and the same on the rest. Cost per candidate: Haiku
about $0.0002, Sonnet about $0.0031 (around 18×). On this data, the cheaper model is enough.

**4. Caching.** Running all 28 calls again used 0 new tokens and cost $0, saving $0.046.
Separately, Anthropic's prompt cache roughly halved the first runs' cost, because every
call shares the same long system prompt: it saved about $0.002 on Haiku and $0.048 on
Sonnet. The Batch API wasn't tried: the wrapper has no way to use it.

**5. Consistency.** Haiku answered each of the 14 candidates 5 times (70 answers). The
yes/no answer never changed, for any pattern. Confidence moved by one point on 4
candidates, and the category was always `observability`.

## Known gaps

- **`structured-logging` has no real data.** PetClinic has no correlation-ID logging, so
  this pattern was tested only by the rule's synthetic tests and one hand-made negative
  (the default `logback-spring.xml`). Its accuracy on real code is unknown.
- **The wrong candidates are hand-made.** The rules never produced a wrong candidate on
  PetClinic, so the 6 negatives were written from the guideline's "doesn't count" cases.
  They show the prompt can reject those cases, not how often a rule makes them.
- **Context is thin.** Role and consumers are "unknown" in every prompt, and git history
  is "unknown" for the 5 service-level tracing candidates. Claude decides from the rule's
  evidence alone. (Wrapper owner: Neil.)
- **`tc_signals` aren't all in the snippet.** Some signals (dashboards, "trace IDs
  propagated") describe what would show the benefit, not what the code shows. The
  `stage3-abstraction-v2` rule "only list signals that appear in the snippet" would fix
  this in a v3; v2 is kept frozen.
- **Dev numbers are optimistic.** The rules, the prompt and the labels all follow the same
  guideline; PetClinic has few instances (5 tracing services, 3 timers); and every real
  candidate was a true positive.
- **The code isn't on `main` yet.** These results come from the unmerged branches
  `vatsalya/s2-custom-metrics` (the rule) and `vatsalya/s2-observability-prompt` (the prompt).
