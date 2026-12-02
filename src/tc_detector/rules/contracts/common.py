"""Helpers shared by the contracts rules. Owner: Abhi (B).

Services, their names and their files come from the scanner's inventory
(tc_detector.scanner), like every other rule area, so the contracts rules have no service
finder of their own and name services the way the labels do. Each rule reads one of the
scanner's file groups: `java` for DTOs, `specs` for OpenAPI/Swagger, `schemas` for .proto
and .avsc, and `config` for schema-registry settings. The scanner already leaves out test
code and build output.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from tc_detector.contracts.ids import SNIPPET_MAX_CHARS
from tc_detector.scanner import Inventory, scan

_TRUNCATED = "\n[... truncated]"


@dataclass(frozen=True)
class Service:
    """One service: its folder on disk, its name, and its files by scanner group."""

    root: Path
    name: str
    # Paths relative to `root`, per scanner group. Left out of ==/hash: root and name
    # already identify the service.
    files: Mapping[str, list[str]] = field(default_factory=dict, compare=False, repr=False)


def load_services(
    repo: Path | str,
    repo_name: str | None,
    commit: str | None,
    inventory: Inventory | None,
) -> tuple[Path, Inventory, list[Service]]:
    """The repo folder, its inventory (the one passed in, or a fresh scan) and its services."""
    repo = Path(repo).resolve()
    inv = inventory or scan(repo, repo_name, commit)
    return repo, inv, [Service(repo / s.root, s.name, s.files) for s in inv.services]


def service_files(service: Service, group: str, suffixes: tuple[str, ...] = ()) -> list[Path]:
    """Files of one scanner group in this service, optionally only those ending in `suffixes`."""
    return sorted(
        service.root / rel
        for rel in service.files.get(group, [])
        if not suffixes or rel.endswith(suffixes)
    )


def trim_snippet(lines: list[str]) -> str:
    """Join lines, cutting at a line boundary to stay within SNIPPET_MAX_CHARS."""
    text = "\n".join(lines)
    if len(text) <= SNIPPET_MAX_CHARS:
        return text
    cut = text[: SNIPPET_MAX_CHARS - len(_TRUNCATED)]
    if "\n" in cut:
        cut = cut[: cut.rindex("\n")]
    return cut + _TRUNCATED
