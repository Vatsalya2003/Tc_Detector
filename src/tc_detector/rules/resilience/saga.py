"""S12: sagas. Owner: Neil (C).

Pattern `saga`, category `modularity`, matching unit `service` (GUIDELINES.md): "a business
action across several services, where each step has a compensating undo step". One saga is
one label: the coordinating service (orchestration) or the service that starts it
(choreography).

What makes a service a candidate (strongest first; one candidate per service):

- Library (`modularity-saga-library-01`): a saga from Axon (`@Saga`, `@StartSaga`,
  `@SagaEventHandler`), Eventuate Tram (`SimpleSaga`, `SagaDefinition`,
  `.withCompensation(...)`) or Temporal (`Saga`, `addCompensation`), in a file that
  imports that library.
- Orchestration (`modularity-saga-orchestration-01`): a `try` whose body calls at least
  two steps (distinct receivers), at least one of them another service, and whose `catch`
  undoes a step: an undo-named method (`cancel`, `refund`, `release`, `compensate`, ...)
  on a receiver the `try` called, or a `compensate*` / `undo*` method.
- Choreography (`modularity-saga-choreography-01`): the service has a message listener
  (`@KafkaListener`, `@RabbitListener`, `@JmsListener`, `@StreamListener`, `@SqsListener`)
  for a failure event that calls an undo-named method, and it also publishes events from
  an entry point outside the listeners, so it starts flows. A helper that only listeners
  call (`private void emit(...)`) is not an entry point. A service that only reacts to
  events and compensates gets no candidate (GUIDELINES.md, edge cases).

"Another service" means a receiver whose type is a `@FeignClient` interface of the same
service, or ends in Client/Gateway/Proxy/Api, or is RestTemplate/WebClient/RestClient; a
receiver whose type isn't declared in the file is judged by its name the same way.

Deliberately not detected:

- A local `@Transactional`, or a `catch` that rolls back a transaction, session or
  connection: not a saga (GUIDELINES.md). Likewise a `catch` that releases a lock,
  semaphore, permit or latch, or cancels a future: housekeeping, not compensation. An
  undo only counts on a receiver that was a step, not one nested in an argument.
- Calls to several services with no undo step (e.g. PetClinic's api-gateway).
- Reactive orchestration (`onErrorResume(...)` undoing steps), functional Spring Cloud
  Stream consumers, and libraries the guideline doesn't list (MicroProfile LRA, Camel saga,
  Seata). Known limitations.
- Test code (the scanner skips `src/test`).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import tree_sitter_java as tsjava
from tree_sitter import Language, Node, Parser

from tc_detector.contracts.candidate import Candidate, Category
from tc_detector.contracts.enums import Unit
from tc_detector.rules.resilience.common import rule_main, trim_snippet
from tc_detector.scanner import scan
from tc_detector.scanner.inventory import Inventory, Service

PATTERN = "saga"
CATEGORY = Category.MODULARITY
RULE_LIBRARY = "modularity-saga-library-01"
RULE_ORCHESTRATION = "modularity-saga-orchestration-01"
RULE_CHOREOGRAPHY = "modularity-saga-choreography-01"
_PRIORITY = (RULE_LIBRARY, RULE_ORCHESTRATION, RULE_CHOREOGRAPHY)

_parser = Parser(Language(tsjava.language()))

# Library sagas: (import prefix, what marks a saga in a file importing it).
_LIBRARIES = (
    ("Axon", "org.axonframework", re.compile(r"@(?:Saga|StartSaga|SagaEventHandler)\b")),
    (
        "Eventuate Tram",
        "io.eventuate.tram.sagas",
        re.compile(r"\b(?:SimpleSaga|SagaDefinition)\b|\.withCompensation\s*\("),
    ),
    ("Temporal", "io.temporal", re.compile(r"\bnew\s+Saga\s*\(|\.addCompensation\s*\(")),
)

_UNDO = re.compile(
    r"^(?:cancel|compensat|undo|rollback|revert|refund|release|reverse|void|restore|"
    r"unreserve|unbook|delete|remove)",
    re.IGNORECASE,
)
_UNDO_ANY_RECEIVER = re.compile(r"^(?:compensat|undo)", re.IGNORECASE)
_REMOTE_TYPE = re.compile(r"(?:Client|Gateway|Proxy|Api)$")
_HTTP_TYPES = {"RestTemplate", "WebClient", "RestClient"}
# Rolling back a local transaction is not compensation.
# Undo-named calls on these are housekeeping, not compensation: rolling back a local
# transaction, releasing a lock or permit, cancelling a future.
_NOT_COMPENSATION = re.compile(
    r"transaction|^tx|session|connection|entitymanager|"
    r"lock|semaphore|permit|latch|mutex|barrier|future",
    re.IGNORECASE,
)
_NOT_A_STEP = re.compile(r"^(?:log|logger|LOG|LOGGER|System\.out|System\.err)$")
_LISTENERS = {"KafkaListener", "RabbitListener", "JmsListener", "StreamListener", "SqsListener"}
_FAILURE = re.compile(r"fail|reject|cancel|declin|compensat|timeout|error|revert", re.IGNORECASE)
_PUBLISHER = re.compile(
    r"(?:KafkaTemplate|RabbitTemplate|AmqpTemplate|JmsTemplate|StreamBridge|Publisher|Producer)$",
    re.IGNORECASE,
)
_PUBLISH_CALLS = {"send", "sendDefault", "convertAndSend", "publish"}


# ---------------------------------------------------------------- tree helpers


def _text(node: Node | None) -> str:
    return node.text.decode("utf-8", errors="replace") if node is not None else ""


def _walk(node: Node) -> Iterator[Node]:
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def _simple(type_text: str) -> str:
    """`Map<String, X>` -> `Map`; `io.x.PaymentsClient` -> `PaymentsClient`."""
    return type_text.split("<", 1)[0].strip().split(".")[-1]


def _annotations(decl: Node) -> list[str]:
    for child in decl.children:
        if child.type == "modifiers":
            return [
                _simple(_text(a.child_by_field_name("name")))
                for a in child.children
                if a.type in ("annotation", "marker_annotation")
            ]
    return []


def _line(node: Node) -> int:
    return node.start_point[0] + 1


def _calls(node: Node | None) -> list[tuple[str, str]]:
    """(receiver, method) of every call under `node`; "this" for an unqualified call."""
    if node is None:
        return []
    out = []
    for n in _walk(node):
        if n.type == "method_invocation":
            receiver = _text(n.child_by_field_name("object")) or "this"
            out.append((receiver, _text(n.child_by_field_name("name"))))
    return out


def _steps(body: Node | None) -> list[tuple[str, str]]:
    """Calls in `body` that are steps: not nested in another call's arguments, so
    `payments.charge(order.id())` is one step, not two."""
    out = []
    for n in _walk(body) if body is not None else ():
        if n.type != "method_invocation":
            continue
        p = n.parent
        while p is not None and p != body and p.type != "argument_list":
            p = p.parent
        if p is not None and p.type == "argument_list":
            continue
        receiver = _text(n.child_by_field_name("object")) or "this"
        if not _NOT_A_STEP.match(receiver):
            out.append((receiver, _text(n.child_by_field_name("name"))))
    return out


def _variable_types(root: Node) -> dict[str, str]:
    """Declared names (fields, parameters, locals) and their simple types, file-wide."""
    types = {}
    for n in _walk(root):
        if n.type in ("field_declaration", "local_variable_declaration"):
            t = _simple(_text(n.child_by_field_name("type")))
            for d in n.children:
                if d.type == "variable_declarator":
                    types[_text(d.child_by_field_name("name"))] = t
        elif n.type == "formal_parameter":
            t = _simple(_text(n.child_by_field_name("type")))
            types[_text(n.child_by_field_name("name"))] = t
    return types


def _enclosing_method(node: Node) -> Node | None:
    n = node.parent
    while n is not None and n.type not in ("method_declaration", "constructor_declaration"):
        n = n.parent
    return n


# --------------------------------------------------------------------- per file


@dataclass
class Signals:
    library: list[str] = field(default_factory=list)
    orchestration: list[str] = field(default_factory=list)
    compensating_handlers: list[str] = field(default_factory=list)
    publishes: list[str] = field(default_factory=list)  # from outside any listener


def _is_remote(receiver: str, types: dict[str, str], feign: set[str]) -> bool:
    name = receiver.removeprefix("this.")
    t = types.get(name, name[:1].upper() + name[1:])
    if "Repository" in t or "Dao" in t:
        return False
    return t in feign or t in _HTTP_TYPES or bool(_REMOTE_TYPE.search(t))


def _not_compensation(receiver: str, types: dict[str, str]) -> bool:
    name = receiver.removeprefix("this.")
    t = types.get(name, "")
    return bool(_NOT_COMPENSATION.search(name) or _NOT_COMPENSATION.search(t))


def library_signals(code: str, imports: list[str], where: str) -> list[str]:
    found = []
    for name, prefix, marker in _LIBRARIES:
        if any(i.startswith(prefix) for i in imports) and (m := marker.search(code)):
            line = code.count("\n", 0, m.start()) + 1
            found.append(f"{where}:{line}: {name} saga ({m.group().strip()})")
    return found


def orchestration_signals(
    root: Node, types: dict[str, str], feign: set[str], where: str
) -> list[str]:
    found = []
    for n in _walk(root):
        if n.type not in ("try_statement", "try_with_resources_statement"):
            continue
        tried = _steps(n.child_by_field_name("body"))
        receivers = {r for r, _ in tried}
        if len(receivers) < 2 or not any(_is_remote(r, types, feign) for r in receivers):
            continue
        # A step may also come before the try (charge, then try the rest), so an undo
        # counts on any receiver that was a step of the method. Calls nested in arguments
        # (`pricing.adjust(f.get(...))`) are not steps, so `f.cancel` can't qualify.
        method = _enclosing_method(n)
        stepped = {r for r, _ in _steps(method.child_by_field_name("body"))} if method else set()
        undo = [
            f"{r}.{m}"
            for c in n.children
            if c.type == "catch_clause"
            for r, m in _calls(c.child_by_field_name("body"))
            if not _not_compensation(r, types)
            and (
                (_UNDO.match(m) and (r in receivers or r in stepped))
                or (_UNDO_ANY_RECEIVER.match(m) and not _NOT_A_STEP.match(r))
            )
        ]
        if not undo:
            continue
        name = _text(method.child_by_field_name("name")) if method else "?"
        steps = ", ".join(dict.fromkeys(f"{r}.{m}" for r, m in tried))
        found.append(
            f"{where}:{_line(n)}-{n.end_point[0] + 1}: {name}() tries {steps}; "
            f"on failure undoes {', '.join(dict.fromkeys(undo))}"
        )
    return found


def _is_private(method: Node) -> bool:
    return any(
        c.type == "modifiers" and any(m.type == "private" for m in c.children)
        for c in method.children
    )


def _entry_points(methods: list[Node]) -> set[str]:
    """Methods that start work from outside the listeners: not a listener, and either
    callable from outside with no caller in this file, or called by such a method.

    A helper only listeners call (e.g. `private void emit(...)`) is not an entry point,
    so a participant that publishes through it doesn't look like a saga starter.
    """
    listener = {
        _text(m.child_by_field_name("name")) for m in methods if set(_annotations(m)) & _LISTENERS
    }
    private = {_text(m.child_by_field_name("name")) for m in methods if _is_private(m)}
    callers: dict[str, set[str]] = {}
    for m in methods:
        caller = _text(m.child_by_field_name("name"))
        for r, called in _calls(m.child_by_field_name("body")):
            if r == "this" and called != caller:
                callers.setdefault(called, set()).add(caller)

    def entry(name: str, seen: frozenset[str]) -> bool:
        if name in listener:
            return False
        cs = callers.get(name)
        if not cs:  # nobody here calls it: an entry point unless it's private
            return name not in private
        return any(entry(c, seen | {name}) for c in cs - seen)

    names = {_text(m.child_by_field_name("name")) for m in methods}
    return {n for n in names if entry(n, frozenset())}


def choreography_signals(root: Node, types: dict[str, str], where: str, sig: Signals) -> None:
    methods = [n for n in _walk(root) if n.type == "method_declaration"]
    entries = _entry_points(methods)
    for n in methods:
        listens = set(_annotations(n)) & _LISTENERS
        name = _text(n.child_by_field_name("name"))
        body = n.child_by_field_name("body")
        if listens:
            subject = _text(n.child_by_field_name("parameters")) + name
            for a in n.children:
                if a.type == "modifiers":
                    subject += _text(a)  # the topic / queue names
            undo = [f"{r}.{m}" for r, m in _calls(body) if _UNDO.match(m) and r != "this"]
            if _FAILURE.search(subject) and undo:
                sig.compensating_handlers.append(
                    f"{where}:{_line(n)}: @{sorted(listens)[0]} {name}() undoes "
                    f"{', '.join(dict.fromkeys(undo))}"
                )
            continue
        if name not in entries:
            continue
        for r, m in _calls(body):
            t = types.get(r.removeprefix("this."), r)
            if m in _PUBLISH_CALLS and _PUBLISHER.search(t):
                sig.publishes.append(f"{where}:{_line(n)}: {name}() publishes via {r}.{m}")
                break


def scan_java(source: bytes, where: str, feign: set[str], sig: Signals) -> None:
    root = _parser.parse(source).root_node
    imports = [
        _text(c).removeprefix("import").removeprefix(" static").strip(" ;")
        for c in root.children
        if c.type == "import_declaration"
    ]
    # Comments blanked (newlines kept), so a commented-out @Saga doesn't count.
    blanked = bytearray(source)
    for n in _walk(root):
        if n.type in ("line_comment", "block_comment"):
            for i in range(n.start_byte, n.end_byte):
                if blanked[i] not in (0x0A, 0x0D):
                    blanked[i] = 0x20
    code = blanked.decode("utf-8", errors="replace")
    types = _variable_types(root)
    sig.library += library_signals(code, imports, where)
    sig.orchestration += orchestration_signals(root, types, feign, where)
    choreography_signals(root, types, where, sig)


def feign_clients(source: bytes) -> set[str]:
    """Names of interfaces annotated @FeignClient in one file."""
    root = _parser.parse(source).root_node
    return {
        _text(n.child_by_field_name("name"))
        for n in _walk(root)
        if n.type == "interface_declaration" and "FeignClient" in _annotations(n)
    }


# ------------------------------------------------------------------- per service


def collect(repo: Path, service: Service) -> Signals:
    folder = repo if service.root == "." else repo / service.root
    sources = {rel: (folder / rel).read_bytes() for rel in service.files["java"]}
    feign = set().union(*(feign_clients(s) for s in sources.values())) if sources else set()
    sig = Signals()
    for rel, source in sources.items():
        scan_java(source, rel, feign, sig)
    return sig


def verdict(sig: Signals) -> tuple[str, list[str]] | None:
    """(rule id, evidence lines) if the service is a saga candidate."""
    evidence = []
    rules = []
    if sig.library:
        rules.append(RULE_LIBRARY)
        evidence += [f"strong: library: {s}" for s in sig.library]
    if sig.orchestration:
        rules.append(RULE_ORCHESTRATION)
        evidence += [f"strong: orchestration: {s}" for s in sig.orchestration]
    if sig.compensating_handlers and sig.publishes:
        rules.append(RULE_CHOREOGRAPHY)
        evidence += [f"strong: compensating handler: {s}" for s in sig.compensating_handlers]
        evidence += [f"strong: starts flows: {s}" for s in sig.publishes]
    if not rules:
        return None
    return min(rules, key=_PRIORITY.index), evidence


def detect(
    repo: Path | str,
    repo_name: str | None = None,
    commit: str | None = None,
    inventory: Inventory | None = None,
) -> list[Candidate]:
    """One service-unit candidate per service that coordinates or starts a saga."""
    repo = Path(repo).resolve()
    inv = inventory or scan(repo, repo_name, commit)
    candidates = []
    for service in inv.services:
        found = verdict(collect(repo, service))
        if found is None:
            continue
        rule_id, evidence = found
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
                rule_id=rule_id,
                snippet=trim_snippet([f"saga candidate: service {service.name}", *evidence]),
            )
        )
    return candidates


def main(argv: list[str] | None = None) -> int:
    return rule_main("python -m tc_detector.rules.resilience.saga", detect, argv)


if __name__ == "__main__":
    raise SystemExit(main())
