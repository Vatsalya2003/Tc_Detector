"""S12: health checks. Owner: Neil (C).

Pattern `health-checks`, category `automation`, matching unit `service`: a working health
endpoint is a property of the whole service, not of one file or line (GUIDELINES.md).

A service is a candidate when it has at least one of the guideline's signals:

- `spring-boot-starter-actuator` declared in the service's own build file
  (gives `/actuator/health`).
- A custom health indicator: a class implementing or extending one of actuator's health
  types, or a `@Bean` method returning one. The file must import
  `org.springframework.boot.actuate.health` (or name it in full), so an unrelated type
  that happens to be called `HealthIndicator` doesn't count.
- A Kubernetes `livenessProbe` / `readinessProbe` / `startupProbe` in a YAML file inside
  the service folder.

Supporting evidence, listed in the snippet but never enough on its own: `management.*`
health settings in the service's config (they do nothing without actuator).

Deliberately not detected:

- Health checks in a root `docker-compose.yml` or other files outside every service: they
  can't be labelled (GUIDELINES.md, known limitation).
- Actuator inherited from a parent pom without being declared in the service's own build
  file. Known limitation; it would need the parent pom resolved.
- Test code (the scanner skips `src/test`).

Services, names and files come from the scanner, like the other service-level rules.
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass, field
from pathlib import Path

from tc_detector.contracts.candidate import Candidate, Category
from tc_detector.contracts.enums import Unit
from tc_detector.rules.resilience.common import trim_snippet
from tc_detector.scanner import scan
from tc_detector.scanner.inventory import Inventory, Service
from tc_detector.scanner.walk import walk_files

PATTERN = "health-checks"
CATEGORY = Category.AUTOMATION
RULE_ID = "automation-health-checks-01"

_ACTUATOR = re.compile(r"\bspring-boot-starter-actuator\b")
_ACTUATE_HEALTH = re.compile(r"\borg\.springframework\.boot\.actuate\.health\b")
_HEALTH_TYPES = (
    r"(?:HealthIndicator|ReactiveHealthIndicator|AbstractHealthIndicator|"
    r"AbstractReactiveHealthIndicator|HealthContributor|ReactiveHealthContributor|"
    r"CompositeHealthContributor|CompositeReactiveHealthContributor)"
)
# `class X implements HealthIndicator`, `class X extends AbstractHealthIndicator`, ...
_HEALTH_CLASS = re.compile(
    rf"\b(?:class|record)\s+(\w+)[^{{;]*\b(?:implements|extends)\b[^{{;]*\b{_HEALTH_TYPES}\b"
)
# `@Bean HealthIndicator dbHealth(...)`, possibly with modifiers in between.
_HEALTH_BEAN = re.compile(rf"@Bean\b[^;{{}}]*?\b{_HEALTH_TYPES}\s+(\w+)\s*\(")
_PROBE = re.compile(r"^\s*(livenessProbe|readinessProbe|startupProbe)\s*:", re.MULTILINE)
# Health settings in application.yml / .properties: supporting evidence only.
_HEALTH_SETTING = re.compile(r"\bhealth\b|\bprobes\b", re.IGNORECASE)
_MANAGEMENT = re.compile(r"^\s*management[.:]", re.MULTILINE)

_XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_JAVA_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)


def _blank(pattern: re.Pattern[str], text: str) -> str:
    """Replace matches with spaces but keep newlines, so line numbers stay right."""
    return pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


@dataclass
class Evidence:
    strong: list[str] = field(default_factory=list)
    supporting: list[str] = field(default_factory=list)


# ------------------------------------------------------------------- signals


def build_signals(text: str, where: str) -> list[str]:
    """`spring-boot-starter-actuator` in a pom.xml or Gradle build, outside comments."""
    code = _blank(_XML_COMMENT, text) if where.endswith(".xml") else _blank(_JAVA_COMMENT, text)
    lines = text.splitlines()
    return [
        f"{where}:{n}: {lines[n - 1].strip()}"
        for n in sorted({_line_of(code, m.start()) for m in _ACTUATOR.finditer(code)})
    ]


def java_signals(text: str, where: str) -> list[str]:
    """Custom health indicators, only in files that use actuator's health package."""
    code = _blank(_JAVA_COMMENT, text)
    if not _ACTUATE_HEALTH.search(code):  # an import or a fully qualified name
        return []
    found = []
    for m in _HEALTH_CLASS.finditer(code):
        found.append(f"{where}:{_line_of(code, m.start())}: health indicator class {m.group(1)}")
    for m in _HEALTH_BEAN.finditer(code):
        found.append(f"{where}:{_line_of(code, m.start())}: health indicator bean {m.group(1)}()")
    return found


def probe_signals(text: str, where: str) -> list[str]:
    """Kubernetes probes declared in a YAML file."""
    return [
        f"{where}:{_line_of(text, m.start())}: Kubernetes {m.group(1)}"
        for m in _PROBE.finditer(text)
    ]


def config_signals(text: str, where: str) -> list[str]:
    """`management.*` lines that mention health or probes (supporting only)."""
    if not _MANAGEMENT.search(text):
        return []
    found = []
    lines = text.splitlines()
    in_management = False
    for n, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        top_level = not line[:1].isspace()
        if top_level:
            in_management = stripped.startswith(("management:", "management."))
        if (in_management or stripped.startswith("management.")) and _HEALTH_SETTING.search(
            stripped
        ):
            found.append(f"{where}:{n}: {stripped}")
    return found


def collect(repo: Path, service: Service) -> Evidence:
    """Every signal for one service, from its own folder only."""
    ev = Evidence()
    folder = repo if service.root == "." else repo / service.root
    for rel in service.files["build"]:
        ev.strong += build_signals(_read(folder / rel), rel)
    for rel in service.files["java"]:
        ev.strong += java_signals(_read(folder / rel), rel)
    for rel in service.files["config"]:
        ev.supporting += config_signals(_read(folder / rel), rel)
    # Kubernetes manifests are in no scanner group, so look at every YAML file in the
    # service folder (the scanner's walk skips tests and build output).
    config = set(service.files["config"])
    for rel in walk_files(folder):
        if rel.endswith((".yml", ".yaml")) and rel not in config:
            ev.strong += probe_signals(_read(folder / rel), rel)
    return ev


# ------------------------------------------------------------------- output


def _snippet(service: str, ev: Evidence) -> str:
    lines = [f"health-checks candidate: service {service}"]
    lines += [f"strong: {s}" for s in ev.strong]
    lines += [f"supporting: {s}" for s in ev.supporting]
    return trim_snippet(lines)


def detect(
    repo: Path | str,
    repo_name: str | None = None,
    commit: str | None = None,
    inventory: Inventory | None = None,
) -> list[Candidate]:
    """One service-unit candidate per service with at least one strong signal."""
    repo = Path(repo).resolve()
    inv = inventory or scan(repo, repo_name, commit)
    candidates = []
    for service in inv.services:
        ev = collect(repo, service)
        if not ev.strong:
            continue
        candidates.append(
            Candidate.create(
                repo=inv.repo,
                commit=inv.commit,
                service=service.name,
                file=None,
                line_start=None,
                line_end=None,
                unit=Unit.SERVICE,
                pattern=PATTERN,
                category=CATEGORY,
                rule_id=RULE_ID,
                snippet=_snippet(service.name, ev),
            )
        )
    return candidates


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m tc_detector.rules.resilience.health_checks")
    p.add_argument("repo_path", type=Path)
    p.add_argument("--repo-name", help="targets.yaml name; defaults to the folder name")
    p.add_argument("--commit", help="pinned SHA; defaults to the checkout's HEAD")
    args = p.parse_args(argv)
    for candidate in detect(args.repo_path, args.repo_name, args.commit):
        print(candidate.to_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
