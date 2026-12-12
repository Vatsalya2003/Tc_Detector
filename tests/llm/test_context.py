"""Prompt context: service role and consumers from the scanner, git history, line numbers."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tc_detector.llm.context import build_context, numbered_snippet, repo_path, service_facts
from tc_detector.scanner import scan
from tc_detector.scanner.inventory import Inventory, Service

# ------------------------------------------------------------------ line numbers


def test_raw_lines_are_numbered():
    c = {"snippet": "a\nb", "line_start": 9, "line_end": 10}
    assert numbered_snippet(c) == " 9 | a\n10 | b"


def test_a_snippet_that_is_not_the_raw_range_is_left_alone():
    """E.g. a feature-flag rule showing the check plus the property it reads."""
    c = {
        "snippet": "@ConditionalOnProperty(...)\n# reads: app.flag",
        "line_start": 40,
        "line_end": 40,
    }
    assert numbered_snippet(c) == c["snippet"]


def test_a_truncated_snippet_is_still_numbered():
    c = {"snippet": "a\nb\n[... truncated]", "line_start": 5, "line_end": 50}
    assert numbered_snippet(c) == "5 | a\n6 | b\n[... truncated]"


def test_file_and_service_units_are_not_numbered():
    assert numbered_snippet({"snippet": "a", "line_start": None, "line_end": None}) == "a"


# ------------------------------------------------------------- a small target repo

APP_NAME = "spring:\n  application:\n    name: {}\n"

FILES = {
    # Folder names differ from service names on purpose: paths must come from the scanner.
    "edge-svc/pom.xml": "<project/>",
    "edge-svc/src/main/resources/application.yml": (
        "spring:\n  application:\n    name: edge\n"
        "  cloud:\n    gateway:\n      routes:\n        - id: orders\n          uri: lb://orders\n"
    ),
    "orders-svc/pom.xml": "<project/>",
    "orders-svc/src/main/resources/application.yml": (
        "spring:\n  application:\n    name: orders\n"
        "  config:\n    import: configserver:http://settings:8888\n"
    ),
    # A business service that calls another through lb:// is still not a gateway.
    "orders-svc/src/main/java/shop/Stock.java": (
        'class Stock { String url = "lb://inventory/items"; }\n'
    ),
    # A discovery lookup by name is a call too.
    "edge-svc/src/main/java/shop/Lookup.java": (
        'class Lookup { Object u = discoveryClient.getInstances("inventory").get(0); }\n'
    ),
    "inventory-svc/pom.xml": "<project/>",
    "inventory-svc/src/main/resources/application.yml": APP_NAME.format("inventory"),
    "settings-svc/pom.xml": (
        "<project><artifactId>spring-cloud-config-server</artifactId></project>"
    ),
    "settings-svc/src/main/resources/application.yml": APP_NAME.format("settings"),
}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@x", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def target(tmp_path: Path) -> Path:
    for rel, text in FILES.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "one")
    # A second person touches the orders service, so its folder has 2 commits, 2 people.
    (tmp_path / "orders-svc/NOTES.md").write_text("notes\n")
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=U",
            "-c",
            "user.email=u@x",
            "add",
            "orders-svc/NOTES.md",
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=U",
            "-c",
            "user.email=u@x",
            "commit",
            "-q",
            "-m",
            "two",
        ],
        check=True,
        capture_output=True,
    )
    return tmp_path


# ------------------------------------------------------------------ service facts


def test_roles_and_consumers_come_from_the_scanned_services(target):
    facts = service_facts(target, scan(target, repo_name="shop"))
    assert facts["edge"].role.startswith("API gateway")
    assert facts["settings"].role.startswith("config server")
    assert facts["orders"].role == "business service"  # lb:// call, but no routes
    assert facts["orders"].consumers == ("edge",)
    assert facts["inventory"].consumers == ("edge", "orders")  # getInstances + lb://
    assert facts["settings"].consumers_text == "1 (orders)"
    assert facts["edge"].consumers_text.startswith("0 services in this repo call it")


def test_a_repo_with_messaging_never_claims_nobody_calls_a_service(tmp_path):
    """Services that talk over Kafka have callers _calls can't see."""
    files = {
        "orders-svc/pom.xml": "<project><artifactId>spring-kafka</artifactId></project>",
        "orders-svc/src/main/resources/application.yml": APP_NAME.format("orders"),
        "billing-svc/pom.xml": "<project/>",
        "billing-svc/src/main/resources/application.yml": APP_NAME.format("billing"),
        "billing-svc/src/main/java/shop/Pay.java": 'class Pay { String u = "lb://orders"; }\n',
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    facts = service_facts(tmp_path, scan(tmp_path, repo_name="shop", commit="abc1234"))
    assert facts["billing"].consumers_text.startswith("unknown: no HTTP callers found")
    assert facts["orders"].consumers_text == (
        "at least 1 over HTTP (billing); callers over messaging are not checked"
    )


def test_paths_resolve_through_the_scanner_not_folder_names():
    inv = Inventory("shop", "abc1234", [Service("orders", "orders-svc", "spring.application.name")])
    assert repo_path(inv, {"service": "orders", "file": "src/A.java"}) == "orders-svc/src/A.java"
    assert repo_path(inv, {"service": "orders", "file": None}) == "orders-svc"
    assert (
        repo_path(inv, {"service": "_repo", "file": "docker-compose.yml"}) == "docker-compose.yml"
    )


# --------------------------------------------------------------------- end to end


def test_service_level_candidate_gets_role_consumers_and_folder_history(target):
    cand = {
        "repo": "shop",
        "commit": "HEAD",
        "service": "orders",
        "file": None,
        "line_start": None,
        "line_end": None,
    }
    ctx = build_context(cand, target)
    assert ctx["service_role"] == "business service"
    assert ctx["n_consumers"] == "1 (edge)"
    # Both commits touched the orders-svc folder, by two different people.
    assert ctx["n_commits"] == 2 and ctx["n_contributors"] == 2


def test_file_candidate_history_uses_the_service_root(target):
    cand = {
        "repo": "shop",
        "commit": "HEAD",
        "service": "inventory",
        "file": "src/main/resources/application.yml",
        "line_start": 1,
        "line_end": 3,
    }
    ctx = build_context(cand, target)
    assert ctx["n_commits"] == 1 and ctx["service_role"] == "business service"


def test_without_a_repo_everything_stays_unknown():
    ctx = build_context({"service": "orders", "file": None})
    assert ctx["service_role"] == ctx["n_consumers"] == ctx["n_commits"] == "unknown"
