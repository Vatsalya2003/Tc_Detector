"""The scoring script: load candidates and labels, match them, print precision and recall.

Run it from the repo root (both options take one or more files):
    uv run python -m tc_detector.eval.score \\
        --candidates results/petclinic/candidates.jsonl --labels ground_truth/petclinic.json

Candidates files are JSON Lines (one candidate per line), which is what the rules print.
Label files are a JSON list, read by load_labels() from contracts/.

To score only some patterns or categories, e.g. one owner's dev-set run against the shared
label file, add --pattern and/or --category (each takes one or more names). Candidates and
labels outside the selection are dropped before matching, so the Overall row covers only
what you selected:
    uv run python -m tc_detector.eval.score --candidates run.jsonl \\
        --labels ground_truth/petclinic.json --category observability

Read matching.py and metrics.py first; this file only loads files, calls them, and prints.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from tc_detector.contracts.candidate import Candidate, Category
from tc_detector.contracts.label import Label, load_labels
from tc_detector.eval.matching import match
from tc_detector.eval.metrics import Score, score_by, score_overall


def load_candidates(path: str | Path) -> list[Candidate]:
    """Read a candidates file (JSON Lines: one candidate per line) and check every line.

    This is the format the rules print (`print(candidate.to_json())`). Blank lines are skipped.
    """
    candidates = []
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    # Count from 1, like editors do, so the error points at the right line.
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        where = f"{path}: line {line_number}"
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{where}: not valid JSON ({error.msg})") from error
        # A JSON list here usually means an old-style file (one list instead of one per line).
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: must be one candidate object (JSON Lines format)")
        try:
            candidates.append(Candidate.from_dict(entry))
        except (TypeError, ValueError) as error:
            raise ValueError(f"{where}: {error}") from error
    return candidates


def select(
    candidates: Iterable[Candidate],
    labels: Iterable[Label],
    patterns: Iterable[str] = (),
    categories: Iterable[str] = (),
) -> tuple[list[Candidate], list[Label]]:
    """Keep only the candidates and labels in the given patterns and categories.

    An empty `patterns` or `categories` means "any". Given both, an item must match both.
    Raises ValueError for a pattern that matches no candidate and no label, since that is
    almost always a typo and would otherwise print an empty report that looks real.
    Categories are a fixed list, so a category with nothing in it is a real result (e.g. a
    test set with no instances of it), not an error; only a name off that list is.
    """
    candidates, labels = list(candidates), list(labels)
    patterns, categories = set(patterns), {str(c) for c in categories}
    items = [*candidates, *labels]
    if unknown := sorted(patterns - {x.pattern for x in items}):
        raise ValueError(f"--pattern {', '.join(unknown)}: matches no candidate or label")
    if unknown := sorted(categories - {c.value for c in Category}):
        raise ValueError(f"--category {', '.join(unknown)}: not a category")

    def keep(item: Candidate | Label) -> bool:
        return (not patterns or item.pattern in patterns) and (
            not categories or str(item.category) in categories
        )

    return [c for c in candidates if keep(c)], [lbl for lbl in labels if keep(lbl)]


@dataclass(frozen=True, slots=True)
class Report:
    """All the scores for one run: overall, then one per pattern and one per category."""

    overall: Score
    by_pattern: list[Score]
    by_category: list[Score]


def evaluate(candidates: Iterable[Candidate], labels: Iterable[Label]) -> Report:
    """Match candidates to labels and score the result."""
    result = match(candidates, labels)
    return Report(
        overall=score_overall(result),
        by_pattern=score_by(result, "pattern"),
        by_category=score_by(result, "category"),
    )


# The table columns after the group name. "found" is how many TC labels got a candidate.
HEADERS = ("candidates", "TP", "FP", "TC labels", "found", "precision", "recall")


def format_report(report: Report) -> str:
    """Turn a report into three plain-text tables."""
    sections = [
        ("Overall", [report.overall]),
        ("By pattern", report.by_pattern),
        ("By category", report.by_category),
    ]
    return "\n\n".join(_table(title, scores) for title, scores in sections)


def _table(title: str, scores: list[Score]) -> str:
    """One titled table: a header line, then one line per score."""
    name_width = max([len("group"), *(len(s.group) for s in scores)])
    col_widths = [max(len(h), 4) for h in HEADERS]  # 4 fits "0.67" and "n/a"

    def line(name: str, cells: Iterable[str]) -> str:
        padded = (cell.rjust(width) for cell, width in zip(cells, col_widths, strict=True))
        return "  ".join([name.ljust(name_width), *padded])

    rows = [line("group", HEADERS), *(line(s.group, _cells(s)) for s in scores)]
    return "\n".join([title, *rows])


def _cells(s: Score) -> list[str]:
    """The numbers for one row, in the same order as HEADERS."""
    counts = [s.candidates, s.true_positives, s.false_positives, s.tc_labels, s.found]
    return [*(str(n) for n in counts), _ratio(s.precision), _ratio(s.recall)]


def _ratio(value: float | None) -> str:
    """0.6666 -> "0.67"; None (nothing to divide by) -> "n/a"."""
    return "n/a" if value is None else f"{value:.2f}"


def main(argv: list[str] | None = None) -> None:
    """Command-line entry point. argv is for tests; normally it comes from the shell."""
    parser = argparse.ArgumentParser(
        prog="python -m tc_detector.eval.score",
        description="Score candidates against human labels: precision and recall "
        "per pattern and per category.",
    )
    parser.add_argument(
        "--candidates",
        nargs="+",
        required=True,
        type=Path,
        help="candidate file(s) in JSON Lines (one candidate per line), as the rules print them",
    )
    parser.add_argument(
        "--labels",
        nargs="+",
        required=True,
        type=Path,
        help="label file(s), one per repo, e.g. ground_truth/petclinic.json",
    )
    parser.add_argument(
        "--pattern",
        nargs="+",
        default=[],
        metavar="PATTERN",
        help="score only these patterns, e.g. custom-metrics distributed-tracing",
    )
    parser.add_argument(
        "--category",
        nargs="+",
        default=[],
        choices=[c.value for c in Category],
        metavar="CATEGORY",
        help="score only these categories: " + ", ".join(c.value for c in Category),
    )
    args = parser.parse_args(argv)

    try:
        candidates = [c for path in args.candidates for c in load_candidates(path)]
        labels = [lbl for path in args.labels for lbl in load_labels(path)]
        candidates, labels = select(candidates, labels, args.pattern, args.category)
    except (OSError, ValueError) as error:
        # A missing or broken file, or a filter that matches nothing: one clear line on
        # stderr, exit code 1, no traceback.
        sys.exit(f"error: {error}")

    # Say what was left out, so a saved report can't be mistaken for a full one.
    filters = [f"pattern {', '.join(args.pattern)}"] if args.pattern else []
    filters += [f"category {', '.join(args.category)}"] if args.category else []
    if filters:
        print(f"Only {'; '.join(filters)}\n")
    print(format_report(evaluate(candidates, labels)))


# Lets you run it as `python -m tc_detector.eval.score`.
if __name__ == "__main__":
    main()
