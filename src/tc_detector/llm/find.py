"""Experiment 2, "everything to Claude": every scanned file goes to Claude, with no rules first.

Each call sends one file (with line numbers) and one or more pattern definitions. Claude
returns the lines that are an instance of a listed pattern. Those become ordinary
Candidates at each pattern's matching unit, so the scorer handles them unchanged.

The command is `tc-find` (find_cli.py). Calls go through the same response cache and cost
log as Stage 3.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from tc_detector.contracts.candidate import Candidate
from tc_detector.contracts.enums import Category, Unit
from tc_detector.llm.prompts import Prompt
from tc_detector.llm.wrapper import Attributor, CallResult
from tc_detector.rules.resilience.common import trim_snippet
from tc_detector.scanner.inventory import Inventory

# ------------------------------------------------------------------ the patterns


@dataclass(frozen=True)
class PatternDef:
    name: str
    category: Category
    unit: Unit
    area: str  # the owner's rules folder: observability, contracts, resilience, abstraction
    definition: str


# The "What it is" line of each pattern in ground_truth/GUIDELINES.md, copied on Dec 1 and
# frozen: a later edit to the guidelines must not quietly change this experiment. Only the
# definition is used. The examples and rulings were written while looking at PetClinic,
# the dev set, so sending them would hand Claude dev-set answers.
PATTERNS: tuple[PatternDef, ...] = (
    PatternDef(
        "gateway",
        Category.ABSTRACTION,
        Unit.SERVICE,
        "abstraction",
        "one service that is the single entry point and routes requests to the other services.",
    ),
    PatternDef(
        "externalised-config",
        Category.CONFIGURABILITY,
        Unit.SERVICE,
        "abstraction",
        "the service loads its config from outside its own code, so config changes need "
        "no rebuild.",
    ),
    PatternDef(
        "feature-flags",
        Category.CONFIGURABILITY,
        Unit.LINE_RANGE,
        "abstraction",
        "a named on/off switch that turns one app feature on or off without a code change.",
    ),
    PatternDef(
        "distributed-tracing",
        Category.OBSERVABILITY,
        Unit.SERVICE,
        "observability",
        "requests carry a trace across services, so one call can be followed end to end.",
    ),
    PatternDef(
        "structured-logging",
        Category.OBSERVABILITY,
        Unit.FILE,
        "observability",
        "logs have a fixed machine-readable shape and carry a correlation/trace ID across "
        "services.",
    ),
    PatternDef(
        "custom-metrics",
        Category.OBSERVABILITY,
        Unit.LINE_RANGE,
        "observability",
        "the app defines its own named metrics for business operations.",
    ),
    PatternDef(
        "versioned-api",
        Category.API_STABILITY,
        Unit.FILE,
        "contracts",
        "the API contract is written down in a spec file that carries a version.",
    ),
    PatternDef(
        "immutable-data-contracts",
        Category.API_STABILITY,
        Unit.FILE,
        "contracts",
        "the objects sent between services can't be changed after creation and tolerate "
        "new fields.",
    ),
    PatternDef(
        "event-schema-versioning",
        Category.MODULARITY,
        Unit.FILE,
        "contracts",
        "events between services have a schema file that can evolve without breaking readers.",
    ),
    PatternDef(
        "circuit-breaker-retry",
        Category.AUTOMATION,
        Unit.LINE_RANGE,
        "resilience",
        "calls to another service stop or retry automatically when that service fails.",
    ),
    PatternDef(
        "health-checks",
        Category.AUTOMATION,
        Unit.SERVICE,
        "resilience",
        "the service exposes a health endpoint that tools can poll to restart or route around it.",
    ),
    PatternDef(
        "saga",
        Category.MODULARITY,
        Unit.SERVICE,
        "resilience",
        "a business action across several services, where each step has a compensating undo step.",
    ),
)
BY_NAME = {p.name: p for p in PATTERNS}
AREAS = ("observability", "contracts", "resilience", "abstraction")


def select_patterns(spec: str) -> list[PatternDef]:
    """An owner area ("resilience"), "all", or comma-separated pattern names."""
    spec = spec.strip()
    if spec == "all":
        return list(PATTERNS)
    if spec in AREAS:
        return [p for p in PATTERNS if p.area == spec]
    names = [n.strip() for n in spec.split(",") if n.strip()]
    unknown = [n for n in names if n not in BY_NAME]
    if unknown or not names:
        raise ValueError(
            f"unknown pattern(s) {unknown or [spec]}: use an area ({', '.join(AREAS)}), "
            "'all', or pattern names separated by commas"
        )
    return [BY_NAME[n] for n in names]


def batches(patterns: list[PatternDef], group: str) -> list[list[PatternDef]]:
    """Which patterns go into each call about one file."""
    if group == "together":
        return [patterns]
    if group == "per-pattern":
        return [[p] for p in patterns]
    raise ValueError(f"group must be 'together' or 'per-pattern', not {group!r}")


# --------------------------------------------------------------------- the prompt

_FIND_V1_SYSTEM = """\
You are a software architecture expert looking for Technical Credit (TC) in a Java \
microservices system. TC is the positive counterpart to Technical Debt: a design decision \
that makes future change cheaper or safer.

You receive one file from one service, with line numbers, and a list of TC patterns, each \
with a one-line definition. Find every place in this file that is an instance of a listed \
pattern. Report only the listed patterns. If the file has none, return an empty list.

For each finding return:
- pattern: the pattern's name exactly as listed
- line_start, line_end: the lines that show it, using the line numbers given
- evidence: one sentence on what in those lines makes it this pattern
- tc_confidence: 1-5 (1 = speculative, 5 = certain)

Return JSON only."""

_FIND_V1_USER = "Patterns to look for:\n{pattern_list}"

# Never edit in place: add find-v2 (e.g. with outside examples) and log it in
# docs/prompt-log.md, so cached answers stay tied to the prompt that produced them.
FIND_V1 = Prompt("find-v1", _FIND_V1_SYSTEM, _FIND_V1_USER)
FIND_PROMPTS = {p.version: p for p in (FIND_V1,)}

# Every pattern is in the enum whatever the call asks for, so the schema (part of the
# cached prefix) is the same for every call; findings for unasked patterns are dropped.
FIND_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "enum": [p.name for p in PATTERNS]},
                    "line_start": {"type": "integer"},
                    "line_end": {"type": "integer"},
                    "evidence": {"type": "string"},
                    "tc_confidence": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
                },
                "required": ["pattern", "line_start", "line_end", "evidence", "tc_confidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}


def numbered(lines: list[str]) -> str:
    width = len(str(len(lines)))
    return "\n".join(f"{i:>{width}} | {text}" for i, text in enumerate(lines, start=1))


def file_block(service: str, file: str, lines: list[str]) -> str:
    """The cached first block: which file this is, then its numbered lines."""
    return f"Service: {service}\nFile: {file}\n\n{numbered(lines)}"


def pattern_block(prompt: Prompt, patterns: list[PatternDef]) -> str:
    listing = "\n".join(f"- {p.name}: {p.definition}" for p in patterns)
    return prompt.user_template.format(pattern_list=listing)


# ---------------------------------------------------------------------- the files

# Bigger files are skipped and listed, so one generated or vendored file can't blow the
# cost or the context. PetClinic's largest scanned file is about 9 KB.
MAX_FILE_CHARS = 40_000


@dataclass(frozen=True)
class Target:
    name: str
    commit: str
    role: str  # dev, dev-config or test


def find_target(folder: Path, targets_file: Path) -> Target | None:
    """The targets.yaml entry whose scanned folder (targets/<name>[/<path>]) is `folder`.

    Labels name the repo as targets.yaml does, so guessing from the folder name would
    give a subfolder target (path: week6-events) the wrong repo name and silent 0 scores.
    """
    import yaml

    if not targets_file.is_file():
        return None
    data = yaml.safe_load(targets_file.read_text(encoding="utf-8")) or {}
    want = folder.resolve()
    for t in data.get("targets") or []:
        scanned = targets_file.parent / "targets" / t["name"]
        if t.get("path"):
            scanned = scanned / t["path"]
        if scanned.resolve() == want:
            return Target(t["name"], str(t["commit"]), t.get("role", "dev"))
    return None


@dataclass(frozen=True)
class FileJob:
    service: str
    file: str  # relative to the service root, as in a candidate
    path: Path  # on disk


def jobs(repo: Path, inventory: Inventory) -> list[FileJob]:
    """Every file the scanner grouped, service by service.

    Files in no service are skipped: a candidate needs a service, and the guidelines
    can't label them, so sending them would only cost money.
    """
    out = []
    for svc in sorted(inventory.services, key=lambda s: s.name):
        base = repo if svc.root == "." else repo / svc.root
        files = sorted({f for group in svc.files.values() for f in group})
        out.extend(FileJob(svc.name, f, base / f) for f in files)
    return out


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


# ------------------------------------------------------------------- the findings


@dataclass(frozen=True)
class Finding:
    service: str
    file: str
    pattern: str
    line_start: int
    line_end: int
    evidence: str
    tc_confidence: int
    model: str


@dataclass
class FileResult:
    findings: list[Finding]
    dropped: int  # answers for an unasked pattern or with impossible line numbers
    call: CallResult


def find_in_file(
    attributor: Attributor,
    job: FileJob,
    lines: list[str],
    patterns: list[PatternDef],
    prompt: Prompt = FIND_V1,
) -> FileResult:
    """One call: the patterns in `patterns` in this one file."""
    call = attributor._call(
        prompt,
        pattern_block(prompt, patterns),
        FIND_SCHEMA,
        candidate_id=f"{job.service}:{job.file}",
        repeat=0,
        kind="find",
        prefix=file_block(job.service, job.file, lines),
    )
    asked = {p.name for p in patterns}
    findings, dropped = [], 0
    for f in (call.fields or {}).get("findings", []):
        if f["pattern"] not in asked or not 1 <= f["line_start"] <= f["line_end"] <= len(lines):
            dropped += 1
            continue
        findings.append(
            Finding(
                job.service,
                job.file,
                f["pattern"],
                f["line_start"],
                f["line_end"],
                f["evidence"],
                f["tc_confidence"],
                call.model,
            )
        )
    return FileResult(findings, dropped, call)


def finding_row(f: Finding, prompt_version: str, group: str) -> dict[str, Any]:
    """One line of the findings log (evidence and confidence, which a Candidate can't hold)."""
    return {**asdict(f), "prompt_version": prompt_version, "group": group}


def _merge(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Overlapping or touching ranges become one, so one block isn't claimed twice."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def to_candidates(
    findings: list[Finding],
    file_lines: dict[tuple[str, str], list[str]],
    repo_name: str,
    commit: str,
) -> list[Candidate]:
    """Findings at each pattern's matching unit (GUIDELINES.md, "Patterns at a glance").

    line_range: one candidate per merged range. file: one per file. service: one per
    service, with the strongest finding's lines as its snippet.
    """
    groups: dict[tuple[str, str | None, str], list[Finding]] = defaultdict(list)
    for f in findings:
        unit = BY_NAME[f.pattern].unit
        groups[(f.service, None if unit == Unit.SERVICE else f.file, f.pattern)].append(f)

    out = []
    for (service, file, pattern), group in sorted(groups.items(), key=lambda kv: str(kv[0])):
        p = BY_NAME[pattern]
        common = {
            "repo": repo_name,
            "commit": commit,
            "service": service,
            "pattern": pattern,
            "category": p.category,
            "rule_id": f"{p.category}-claude-find-01",
        }
        if p.unit == Unit.LINE_RANGE:
            lines = file_lines[(service, file)]
            for start, end in _merge([(f.line_start, f.line_end) for f in group]):
                out.append(
                    Candidate.create(
                        **common,
                        file=file,
                        line_start=start,
                        line_end=end,
                        unit=Unit.LINE_RANGE,
                        snippet=trim_snippet(lines[start - 1 : end]),
                    )
                )
            continue
        best = max(group, key=lambda f: (f.tc_confidence, -f.line_start))
        lines = file_lines[(best.service, best.file)][best.line_start - 1 : best.line_end]
        if p.unit == Unit.FILE:
            snippet = trim_snippet(lines)
        else:
            snippet = trim_snippet([f"{best.file}:{best.line_start}-{best.line_end}", *lines])
        out.append(
            Candidate.create(
                **common,
                file=file,
                line_start=None,
                line_end=None,
                unit=p.unit,
                snippet=snippet,
            )
        )
    return out


# --------------------------------------------------------------------- estimates

# Rough sizes for a cost estimate before any call: ~3.5 characters per token for code,
# the fixed system prompt plus schema, and the answer including thinking at medium effort.
CHARS_PER_TOKEN = 3.5
FIXED_TOKENS = 700
OUTPUT_TOKENS_PER_CALL = 600


def estimate_tokens(
    texts: list[str], patterns: list[PatternDef], group: str, prompt: Prompt = FIND_V1
) -> tuple[int, int, int]:
    """(calls, input tokens, output tokens) for the whole run, before prompt caching."""
    calls = input_tokens = 0
    for text in texts:
        for batch in batches(patterns, group):
            calls += 1
            chars = len(text) + len(pattern_block(prompt, batch))
            input_tokens += FIXED_TOKENS + round(chars / CHARS_PER_TOKEN)
    return calls, input_tokens, calls * OUTPUT_TOKENS_PER_CALL
