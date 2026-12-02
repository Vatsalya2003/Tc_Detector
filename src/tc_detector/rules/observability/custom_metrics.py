"""custom-metrics detection. Owner: Vatsalya (A).

Pattern `custom-metrics`, category `observability`, matching unit `line_range`
(confirmed by owner). One candidate per metric annotation or meter-creating statement.
See ground_truth/GUIDELINES.md, `custom-metrics`.

Signals (the scanner's `java` group; comments and strings are ignored):
  annotation  @Timed or @Counted on a class or method, also fully qualified
              (@io.micrometer.core.annotation.Timed). Range: the annotation line, or
              down to its closing ")" when its arguments wrap onto more lines.
  meter call  .counter(...), .timer(...) or .gauge(...) on any receiver (registry,
              this.meterRegistry, Metrics), or Counter.builder(...), Timer.builder(...),
              Gauge.builder(...). Range: the one statement that creates the meter, from
              its first line to its ";". Only in a Micrometer file: "io.micrometer"
              appears in the file's code (an import or a fully qualified name), so
              another library's .timer(...) (e.g. RxJava's Observable.timer) never counts.
Identical ranges in one file make one candidate.

Doesn't count (GUIDELINES negative example and edge cases):
  - micrometer-registry-prometheus: build files are never read;
  - a common-tags customizer (registry.config().commonTags(...)): it defines no metric;
  - the TimedAspect / CountedAspect bean: it only makes @Timed work, and the name
    TimedAspect never matches @Timed;
  - anything in comments, strings or test code.

Known gaps (not in GUIDELINES yet; add them there first):
  - DistributionSummary, LongTaskTimer, FunctionCounter and TimeGauge builders, and
    registry.summary(...) / registry.more() calls;
  - @Observed and the Observation API (a distributed-tracing signal today);
  - Kotlin and Groovy sources.

The snippet is exactly the source lines line_start..line_end. llm/context.py numbers
snippet lines from line_start, so an extra header line would shift every number.

Run by hand (prints one candidate JSON per line). Development set only:
    uv run python -m tc_detector.rules.observability.custom_metrics \\
        targets/spring-petclinic-microservices
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from tc_detector.contracts.candidate import Candidate, Category, Unit
from tc_detector.rules.observability.common import files, java_code, line_at, load, trim_snippet
from tc_detector.scanner import Inventory

PATTERN = "custom-metrics"
CATEGORY = Category.OBSERVABILITY
RULE_ID = "observability-custom-metrics-01"

_ANNOTATION = re.compile(r"@(?:[\w.]+\.)?(?:Timed|Counted)\b")
_METER_CALL = re.compile(
    r"\.\s*(?:counter|timer|gauge)\s*\(|\b(?:Counter|Timer|Gauge)\s*\.\s*builder\s*\("
)
# How each bracket changes the nesting depth, reading forward or backward.
_FORWARD = {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}
_BACKWARD = {")": 1, "]": 1, "(": -1, "[": -1}


def _annotation_end(code: str, after: int) -> int:
    """Index of an annotation's last character: its closing ")" if it has arguments."""
    i = after
    while i < len(code) and code[i].isspace():
        i += 1
    if i == len(code) or code[i] != "(":
        return after - 1
    depth = 0
    for j in range(i, len(code)):
        if code[j] == "(":
            depth += 1
        elif code[j] == ")":
            depth -= 1
            if depth == 0:
                return j
    return len(code) - 1


def _statement(code: str, at: int) -> tuple[int, int]:
    """First and last index of the statement holding position `at`.

    Back: to just after the ";", "{" or "}" that ends the previous statement. An
    unmatched "(" is an argument list we sit in, so it belongs to this statement.
    Forward: to the ";" that ends this one, or to the "}" of the block it sits in.
    """
    start, depth = at, 0
    while start > 0 and not (code[start - 1] in ";{}" and depth == 0):
        depth = max(0, depth + _BACKWARD.get(code[start - 1], 0))
        start -= 1
    while code[start].isspace():
        start += 1
    end, depth = at, 0
    while end < len(code) - 1 and not (code[end] == ";" and depth <= 0):
        depth += _FORWARD.get(code[end], 0)
        if depth < 0 and code[end] == "}":
            break  # the block closed: the statement ended without a ";"
        end += 1
    while end > at and (code[end].isspace() or code[end] == "}"):
        end -= 1  # end on the statement's last character, not the line after it
    return start, end


def ranges(text: str) -> list[tuple[int, int]]:
    """(line_start, line_end) of every metric annotation and meter-creating statement."""
    code = java_code(text, keep_strings=False)  # same line numbers, no comments or strings
    found = {
        (line_at(code, m.start()), line_at(code, _annotation_end(code, m.end())))
        for m in _ANNOTATION.finditer(code)
    }
    if "io.micrometer" in code:
        for m in _METER_CALL.finditer(code):
            start, end = _statement(code, m.start())
            found.add((line_at(code, start), line_at(code, end)))
    return sorted(found)


def detect(
    repo: Path | str,
    repo_name: str | None = None,
    commit: str | None = None,
    inventory: Inventory | None = None,
) -> list[Candidate]:
    """Line-range candidates for every metric annotation and meter-creating statement.

    Pass `inventory` to reuse a scan; otherwise the repo is scanned here.
    """
    repo, inv = load(repo, repo_name, commit, inventory)
    candidates = []
    for service in inv.services:
        for rel, text in files(repo, service, "java"):
            source = [line.removesuffix("\r") for line in text.split("\n")]
            for start, end in ranges(text):
                candidates.append(
                    Candidate.create(
                        repo=inv.repo,
                        commit=inv.commit,
                        service=service.name,
                        file=rel,
                        line_start=start,
                        line_end=end,
                        unit=Unit.LINE_RANGE,
                        pattern=PATTERN,
                        category=CATEGORY,
                        rule_id=RULE_ID,
                        snippet=trim_snippet(source[start - 1 : end]),
                    )
                )
    return candidates


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m tc_detector.rules.observability.custom_metrics")
    p.add_argument("repo_path", type=Path)
    p.add_argument("--repo-name", help="targets.yaml name; defaults to the folder name")
    p.add_argument("--commit", help="pinned SHA; defaults to the checkout's HEAD")
    args = p.parse_args(argv)
    for candidate in detect(args.repo_path, args.repo_name, args.commit):
        print(candidate.to_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
