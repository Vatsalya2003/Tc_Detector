"""tc-find (Experiment 2): the pattern table, the requests, and findings -> candidates."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tc_detector.contracts.candidate import Candidate
from tc_detector.llm import Attributor, Settings
from tc_detector.llm.find import (
    AREAS,
    PATTERNS,
    FileJob,
    batches,
    estimate_tokens,
    find_in_file,
    jobs,
    read_lines,
    select_patterns,
    to_candidates,
)
from tc_detector.llm.find_cli import main
from tc_detector.scanner import scan
from tests.llm.fakes import FakeClient, make_response

GUIDELINES = Path(__file__).parents[2] / "ground_truth" / "GUIDELINES.md"
AREA_OWNER = {"observability": "A", "contracts": "B", "resilience": "C", "abstraction": "D"}

# ------------------------------------------------------------------ the patterns


def test_pattern_table_matches_the_guidelines():
    """Name, category, owner and unit as in GUIDELINES.md, "Patterns at a glance"."""
    rows = re.findall(
        r"^\| `([a-z-]+)` \| ([a-z-]+) \| ([A-D]) \| (line_range|file|service)",
        GUIDELINES.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    table = {name: (cat, owner, unit) for name, cat, owner, unit in rows}
    ours = {p.name: (p.category.value, AREA_OWNER[p.area], p.unit.value) for p in PATTERNS}
    assert ours == table


def test_select_patterns():
    assert [p.name for p in select_patterns("resilience")] == [
        "circuit-breaker-retry",
        "health-checks",
        "saga",
    ]
    assert len(select_patterns("all")) == 12
    assert [p.name for p in select_patterns("saga, gateway")] == ["saga", "gateway"]
    assert {a for p in PATTERNS for a in [p.area]} == set(AREAS)
    with pytest.raises(ValueError):
        select_patterns("circuit-breaker")


def test_grouping():
    three = select_patterns("resilience")
    assert batches(three, "together") == [three]
    assert batches(three, "per-pattern") == [[p] for p in three]


# ------------------------------------------------------------ a small target repo

GATEWAY_YML = """\
spring:
  application:
    name: edge
  cloud:
    gateway:
      default-filters:
        - name: CircuitBreaker
          args:
            name: defaultCircuitBreaker
management:
  endpoint:
    health:
      show-details: always
"""

ORDERS_YML = "spring:\n  application:\n    name: orders\n"


@pytest.fixture
def target(tmp_path: Path) -> Path:
    files = {
        "edge-svc/pom.xml": "<project/>",
        "edge-svc/src/main/resources/application.yml": GATEWAY_YML,
        "orders-svc/pom.xml": "<project/>",
        "orders-svc/src/main/resources/application.yml": ORDERS_YML,
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return tmp_path


def _attributor(tmp_path: Path, client: FakeClient) -> Attributor:
    settings = Settings(cache_dir=tmp_path / "cache", cost_log=tmp_path / "cost.jsonl")
    return Attributor(settings, client=client)


def _edge_job(target: Path) -> tuple[FileJob, list[str]]:
    inv = scan(target, repo_name="shop", commit="abc1234")
    job = next(j for j in jobs(target, inv) if j.service == "edge" and j.file.endswith(".yml"))
    return job, read_lines(job.path)


ANSWER = {
    "findings": [
        {
            "pattern": "circuit-breaker-retry",
            "line_start": 6,
            "line_end": 9,
            "evidence": "A default CircuitBreaker filter wraps every route.",
            "tc_confidence": 5,
        },
        {
            "pattern": "health-checks",
            "line_start": 10,
            "line_end": 13,
            "evidence": "The health endpoint is exposed with details.",
            "tc_confidence": 4,
        },
        # Not asked for, and lines past the end of the file: both dropped.
        {"pattern": "gateway", "line_start": 1, "line_end": 3, "evidence": "x", "tc_confidence": 3},
        {
            "pattern": "saga",
            "line_start": 12,
            "line_end": 99,
            "evidence": "x",
            "tc_confidence": 1,
        },
    ]
}


def test_jobs_cover_every_grouped_file_in_every_service(target):
    inv = scan(target, repo_name="shop", commit="abc1234")
    got = [(j.service, j.file) for j in jobs(target, inv)]
    assert got == [
        ("edge", "pom.xml"),
        ("edge", "src/main/resources/application.yml"),
        ("orders", "pom.xml"),
        ("orders", "src/main/resources/application.yml"),
    ]


def test_request_sends_the_numbered_file_as_a_cached_block(target, tmp_path):
    client = FakeClient(make_response(ANSWER))
    job, lines = _edge_job(target)
    find_in_file(_attributor(tmp_path, client), job, lines, select_patterns("resilience"))
    call = client.calls[0]
    file_part, patterns_part = call["messages"][0]["content"]
    assert file_part["cache_control"] == {"type": "ephemeral"}
    assert "File: src/main/resources/application.yml" in file_part["text"]
    assert " 7 |         - name: CircuitBreaker" in file_part["text"]
    assert "- saga: a business action across several services" in patterns_part["text"]
    assert call["output_config"]["format"]["type"] == "json_schema"


def test_unasked_patterns_and_impossible_lines_are_dropped(target, tmp_path):
    job, lines = _edge_job(target)
    client = FakeClient(make_response(ANSWER))
    r = find_in_file(_attributor(tmp_path, client), job, lines, select_patterns("resilience"))
    assert [f.pattern for f in r.findings] == ["circuit-breaker-retry", "health-checks"]
    assert r.dropped == 2


def test_findings_become_valid_candidates_at_each_patterns_unit(target, tmp_path):
    job, lines = _edge_job(target)
    client = FakeClient(make_response(ANSWER))
    r = find_in_file(_attributor(tmp_path, client), job, lines, select_patterns("resilience"))
    cands = to_candidates(r.findings, {(job.service, job.file): lines}, "shop", "abc1234")
    by_pattern = {c.pattern: c for c in cands}

    cb = by_pattern["circuit-breaker-retry"]  # line_range: the raw lines
    assert (cb.unit, cb.line_start, cb.line_end) == ("line_range", 6, 9)
    assert cb.snippet.splitlines()[1] == "        - name: CircuitBreaker"
    assert cb.rule_id == "automation-claude-find-01"

    hc = by_pattern["health-checks"]  # service: no file, snippet says where it was seen
    assert (hc.unit, hc.file, hc.line_start) == ("service", None, None)
    assert hc.snippet.startswith("src/main/resources/application.yml:10-13\n")
    # Every candidate passes the frozen format's checks.
    assert all(Candidate.from_dict(c.to_dict()) == c for c in cands)


def test_overlapping_ranges_for_one_pattern_become_one_candidate(target, tmp_path):
    job, lines = _edge_job(target)
    twice = {
        "findings": [
            {**ANSWER["findings"][0], "line_start": 6, "line_end": 8},
            {**ANSWER["findings"][0], "line_start": 8, "line_end": 9},
        ]
    }
    client = FakeClient(make_response(twice))
    r = find_in_file(_attributor(tmp_path, client), job, lines, select_patterns("resilience"))
    cands = to_candidates(r.findings, {(job.service, job.file): lines}, "shop", "abc1234")
    assert [(c.line_start, c.line_end) for c in cands] == [(6, 9)]


def test_a_repeat_run_is_served_from_the_cache(target, tmp_path):
    job, lines = _edge_job(target)
    client = FakeClient(make_response(ANSWER))
    for _ in range(2):
        r = find_in_file(_attributor(tmp_path, client), job, lines, select_patterns("resilience"))
    assert len(client.calls) == 1 and r.call.cache_hit


# --------------------------------------------------------------------- the command


def test_dry_run_counts_calls_and_spends_nothing(target, capsys):
    rc = main(
        [
            "--repo",
            str(target),
            "--repo-name",
            "shop",
            "--commit",
            "abc1234",
            "--patterns",
            "resilience",
            "--group",
            "per-pattern",
            "--dry-run",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "files: 4" in out and "calls: 12" in out  # 4 files x 3 patterns
    assert "claude-haiku-5-5: ~$" in out


TARGETS_YAML = """\
targets:
  - name: shop-dev
    url: https://example.com/shop.git
    commit: abc1234abc1234abc1234abc1234abc1234abc12
    role: dev
  - name: course-repo
    url: https://example.com/course.git
    commit: def5678def5678def5678def5678def5678def56
    path: week6-events
    role: test
"""


@pytest.fixture
def workspace(tmp_path_factory: pytest.TempPathFactory, target: Path) -> Path:
    """A repo root with targets.yaml, a dev target, and a held-out target with a `path:`."""
    root = tmp_path_factory.mktemp("ws")  # outside `target`, which is copied from
    (root / "targets.yaml").write_text(TARGETS_YAML, encoding="utf-8")
    files = [f for f in target.rglob("*") if f.is_file()]
    for dest in (root / "targets/shop-dev", root / "targets/course-repo/week6-events"):
        for f in files:
            (dest / f.relative_to(target)).parent.mkdir(parents=True, exist_ok=True)
            (dest / f.relative_to(target)).write_bytes(f.read_bytes())
    return root


def _dry(root: Path, folder: str, *extra: str) -> int:
    return main(
        [
            "--repo",
            str(root / folder),
            "--targets",
            str(root / "targets.yaml"),
            "--patterns",
            "resilience",
            "--dry-run",
            *extra,
        ]
    )


def test_repo_name_and_commit_come_from_targets_yaml(workspace, capsys):
    """A `path:` target is named as targets.yaml says, not after its subfolder."""
    assert _dry(workspace, "targets/course-repo/week6-events", "--held-out") == 0
    assert "repo: course-repo @ def5678def56" in capsys.readouterr().err


def test_the_held_out_target_needs_held_out(workspace, capsys):
    assert _dry(workspace, "targets/course-repo/week6-events") == 2
    assert "held-out test set" in capsys.readouterr().err


def test_a_folder_that_is_no_target_needs_a_repo_name(workspace, capsys):
    assert _dry(workspace, "targets/shop-dev/edge-svc") == 2
    assert "pass --repo-name" in capsys.readouterr().err
    assert _dry(workspace, "targets/shop-dev", "--repo-name", "other") == 2


def test_big_files_are_skipped_and_listed(workspace, capsys):
    assert _dry(workspace, "targets/shop-dev", "--max-chars", "100") == 0
    out = capsys.readouterr()
    assert "skipped 1 file(s) over 100 chars" in out.err  # the gateway application.yml
    assert "files: 3" in out.out


def test_estimate_scales_with_grouping():
    texts = ["x" * 3500]
    three = select_patterns("resilience")
    calls_one, in_one, _ = estimate_tokens(texts, three, "together")
    calls_each, in_each, _ = estimate_tokens(texts, three, "per-pattern")
    assert (calls_one, calls_each) == (1, 3)
    assert in_each > 2 * in_one
