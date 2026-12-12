"""Facts the Stage 3 prompt needs beyond the candidate itself.

Everything here must be deterministic for a pinned commit: the rendered prompt
is part of the cache key, so a value like "file age as of today" would silently
break caching and reproducibility. Ages are measured up to the pinned commit.

Service facts (role, consumers) and file paths come from the scanner's Inventory,
so the prompt names services exactly as candidates and labels do.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tc_detector.scanner.inventory import Inventory

_SECONDS_PER_MONTH = 30.44 * 24 * 3600
_ADR_DIRS = ("docs/decisions", "docs/adr", "docs/adrs", "doc/adr", "adr", "architecture/decisions")
_UNKNOWN_HISTORY = {"age_months": "unknown", "n_commits": "unknown", "n_contributors": "unknown"}

# ------------------------------------------------------------------ git history


def _git(repo: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout


def _resolve_commit(commit: str | None) -> str:
    if commit and re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
        return commit
    return "HEAD"


def git_history(repo: Path, path: str, commit: str | None = None) -> dict[str, Any]:
    """Age in months, commit count and contributor count of a file or folder, up to `commit`.

    `path` is relative to `repo`. A file follows renames; a folder (a service-level
    candidate) counts every commit that touched anything under it.
    """
    rev = _resolve_commit(commit)
    head_time = _git(repo, "show", "-s", "--format=%ct", rev)
    follow = ["--follow"] if (repo / path).is_file() else []
    log = _git(repo, "log", *follow, "--format=%at%x09%ae", rev, "--", path)
    rows = [line.split("\t", 1) for line in (log or "").splitlines() if "\t" in line]
    if not head_time or not rows:
        return dict(_UNKNOWN_HISTORY)
    first = min(int(t) for t, _ in rows)
    age = max(0.0, (int(head_time.strip()) - first) / _SECONDS_PER_MONTH)
    return {
        "age_months": round(age),
        "n_commits": len(rows),
        "n_contributors": len({email.lower() for _, email in rows}),
    }


def repo_path(inventory: Inventory, candidate: dict[str, Any]) -> str | None:
    """Where the candidate lives, relative to the scanned folder.

    A candidate's `file` is relative to its service root, so the scanner says where
    that root is. With no file (a service-level candidate) it is the service folder.
    """
    file = candidate.get("file")
    try:
        root = inventory.service_root(candidate.get("service", ""))
    except KeyError:
        return file  # files in no service are written relative to the scanned folder
    if not file:
        return root
    return file if root == "." else f"{root}/{file}"


# ---------------------------------------------------------------- service facts


@dataclass(frozen=True)
class ServiceFacts:
    role: str
    consumers: tuple[str, ...]
    # True when the repo sends messages (Kafka, RabbitMQ, ...): callers over a topic or
    # queue aren't matched, so the HTTP count is a lower bound, never "nobody calls it".
    messaging: bool = False

    @property
    def consumers_text(self) -> str:
        if self.messaging:
            if not self.consumers:
                return (
                    "unknown: no HTTP callers found in this repo, and callers over "
                    "messaging (Kafka/RabbitMQ topics or queues) are not checked"
                )
            return (
                f"at least {len(self.consumers)} over HTTP ({', '.join(self.consumers)}); "
                "callers over messaging are not checked"
            )
        if not self.consumers:
            # Callers from outside the repo (browsers, other systems) can't be seen.
            return "0 services in this repo call it (outside callers can't be seen)"
        return f"{len(self.consumers)} ({', '.join(self.consumers)})"


# Checked in order; the first match names the role. Text comes from the service's
# build, config and Java files as the scanner grouped them.
_ROLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "config server (serves configuration to other services)",
        ("spring-cloud-config-server", "@EnableConfigServer"),
    ),
    (
        "service registry (discovery server)",
        ("spring-cloud-starter-netflix-eureka-server", "@EnableEurekaServer"),
    ),
    ("admin / monitoring server", ("spring-boot-admin-starter-server", "@EnableAdminServer")),
    # Route definitions, not just any lb:// URL: a business service calling another through a
    # load-balanced WebClient also writes "lb://name" but routes nothing.
    (
        "API gateway (routes requests to other services)",
        ("RouteLocator", "uri: lb://", "].uri=lb://"),
    ),
)
_BUSINESS = "business service"

# Any of these in a service's build, config or Java text means services may also talk
# over messaging, which _calls can't follow.
_MESSAGING_SIGNS = (
    "spring-kafka",
    "spring-cloud-stream",
    "spring-rabbit",
    "spring-boot-starter-amqp",
    "spring-jms",
    "@KafkaListener",
    "KafkaTemplate",
    "@RabbitListener",
    "RabbitTemplate",
    "@JmsListener",
    "JmsTemplate",
    "StreamBridge",
)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _service_text(repo: Path, inventory: Inventory, name: str) -> str:
    """Build, config and Java text of one service, joined (what role and calls are read from)."""
    svc = next(s for s in inventory.services if s.name == name)
    base = repo if svc.root == "." else repo / svc.root
    files = [f for group in ("build", "config", "java") for f in svc.files.get(group, [])]
    return "\n".join(_read(base / f) for f in sorted(files))


def _calls(text: str, name: str) -> bool:
    """Does this text call the service `name` by name (URL, Feign, discovery lookup)?"""
    n = re.escape(name)
    patterns = (
        rf"(?:lb|https?)://{n}(?![\w-])",  # lb://visits-service, http://config-server:8888
        rf"@FeignClient\([^)]*[\"']{n}[\"']",  # @FeignClient(name = "visits-service")
        rf"serviceId\s*[:=]\s*[\"']?{n}(?![\w-])",
        # discoveryClient.getInstances("customers-service"), loadBalancerClient.choose("x")
        rf"(?:getInstances|\.choose)\(\s*[\"']{n}[\"']",
    )
    return any(re.search(p, text) for p in patterns)


def service_facts(repo: Path | str, inventory: Inventory) -> dict[str, ServiceFacts]:
    """Role and consumers of every service in the inventory.

    Consumers are the other services whose build, config or Java files call this one by
    name. Calls from outside the repo (browsers, other systems) can't be seen, and neither
    can calls over messaging: if any service uses it, every count says so.
    """
    repo = Path(repo)
    texts = {s.name: _service_text(repo, inventory, s.name) for s in inventory.services}
    messaging = any(sign in t for t in texts.values() for sign in _MESSAGING_SIGNS)
    facts = {}
    for name, text in texts.items():
        role = next((r for r, signs in _ROLES if any(s in text for s in signs)), _BUSINESS)
        users = tuple(sorted(o for o, t in texts.items() if o != name and _calls(t, name)))
        facts[name] = ServiceFacts(role, users, messaging)
    return facts


# --------------------------------------------------------------------- the rest


def existing_adr_titles(repo: Path) -> list[str]:
    """First Markdown heading of each ADR file in the usual ADR folders."""
    titles: list[str] = []
    for rel in _ADR_DIRS:
        d = repo / rel
        if not d.is_dir():
            continue
        for md in sorted(d.glob("*.md")):
            for line in md.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("#"):
                    titles.append(line.lstrip("#").strip())
                    break
    return titles


def numbered_snippet(candidate: dict[str, Any]) -> str:
    """The snippet with real line numbers, only when it IS the lines it claims to be.

    A rule may put a summary or a few chosen lines in the snippet (e.g. a feature-flag
    check plus its property). Numbering those from `line_start` would label lines wrongly,
    so a snippet whose line count doesn't fit the range is shown as written.
    """
    snippet = candidate.get("snippet") or ""
    start, end = candidate.get("line_start"), candidate.get("line_end")
    if not snippet or not start or not end:
        return snippet
    lines = snippet.splitlines()
    body = [ln for ln in lines if not ln.startswith("[... truncated")]
    expected = end - start + 1
    truncated = len(body) < len(lines)
    if len(body) != expected and not (truncated and len(body) < expected):
        return snippet
    width = len(str(start + len(body)))
    return "\n".join(
        text if text.startswith("[... truncated") else f"{start + i:>{width}} | {text}"
        for i, text in enumerate(lines)
    )


def build_context(
    candidate: dict[str, Any],
    repo: Path | str | None = None,
    overrides: dict[str, Any] | None = None,
    *,
    inventory: Inventory | None = None,
    facts: dict[str, ServiceFacts] | None = None,
) -> dict[str, Any]:
    """Everything the prompt template needs besides the candidate.

    Pass `inventory` (and `facts`, from service_facts) when building many contexts for
    one repo; without them the repo is scanned here, once per call.
    """
    ctx: dict[str, Any] = {
        "service_role": "unknown",
        "n_consumers": "unknown",
        **_UNKNOWN_HISTORY,
        "adr_titles": [],
    }
    if repo is not None:
        repo = Path(repo)
        if inventory is None:
            from tc_detector.scanner import scan

            inventory = scan(repo, repo_name=candidate.get("repo"), commit=candidate.get("commit"))
        if facts is None:
            facts = service_facts(repo, inventory)
        f = facts.get(candidate.get("service", ""))
        if f is not None:
            ctx["service_role"] = f.role
            ctx["n_consumers"] = f.consumers_text
        path = repo_path(inventory, candidate)
        if path:
            ctx.update(git_history(repo, path, candidate.get("commit")))
        ctx["adr_titles"] = existing_adr_titles(repo)
    if overrides:
        ctx.update(overrides)
    return ctx
