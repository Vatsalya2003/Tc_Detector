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
  an entry point outside the listeners, so it starts flows. Entry points are worked out
  across all of the service's files (calls matched by method name): a helper that only
  listeners call, whether a `private void emit(...)` or a separate publisher class, is
  not one; a web mapping or `@Scheduled` method always is. A service that only reacts to
  events and compensates gets no candidate (GUIDELINES.md, edge cases).

"Another service" means a receiver whose type is a `@FeignClient` interface of the same
service, or ends in Client/Gateway/Proxy/Api, or is RestTemplate/WebClient/RestClient; a
receiver whose type isn't declared in the file is judged by its name the same way.

Deliberately not detected:

- A local `@Transactional`, or a `catch` that rolls back a transaction, session or
  connection: not a saga (GUIDELINES.md). Likewise a `catch` that releases a lock,
  semaphore, permit or latch, or cancels a future: housekeeping, not compensation (judged
  by the declared type, else the name's last word). An undo only counts on a receiver
  that was a step, not one nested in an argument.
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
# Undo-named calls on these are housekeeping, not compensation: rolling back a local
# transaction, releasing a lock or permit, cancelling a future. Judged by the receiver's
# declared type when the file declares it, else by the last word of its name, so a
# `ParkingPermitClient` or a `blockService` is still a step that can be undone.
_HOUSEKEEPING_TYPE = re.compile(
    r"(?:Transaction|TransactionStatus|TransactionManager|Session|Connection|EntityManager|"
    r"Lock|Semaphore|Latch|Barrier|Phaser|Mutex|Future|FutureTask)$"
)
_HOUSEKEEPING_WORDS = {
    "transaction", "tx", "txmanager", "transactionmanager", "session", "connection",
    "entitymanager", "lock", "semaphore", "permit", "latch", "barrier", "mutex", "future",
}  # fmt: skip
_CAMEL_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z0-9]+")
_NOT_A_STEP = re.compile(r"^(?:log|logger|LOG|LOGGER|System\.out|System\.err)$")
_LISTENERS = {"KafkaListener", "RabbitListener", "JmsListener", "StreamListener", "SqsListener"}
_FAILURE = re.compile(r"fail|reject|cancel|declin|compensat|timeout|error|revert", re.IGNORECASE)
_PUBLISHER = re.compile(
    r"(?:KafkaTemplate|RabbitTemplate|AmqpTemplate|JmsTemplate|StreamBridge|Publisher|Producer)$",
    re.IGNORECASE,
)
_PUBLISH_CALLS = {"send", "sendDefault", "convertAndSend", "publish"}
# Called by the framework, so an entry point even if a listener calls a same-named method.
_ALWAYS_ENTRY = {
    "GetMapping", "PostMapping", "PutMapping", "DeleteMapping", "PatchMapping",
    "RequestMapping", "Scheduled",
}  # fmt: skip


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
class Method:
    """One method, for the service-wide entry-point check."""

    where: str
    name: str
    line: int
    listener: bool
    private: bool
    framework: bool  # a web mapping or @Scheduled: always an entry point
    calls: list[tuple[str, str]]
    publish: str | None  # its first publish call (`kafka.send`), if any


@dataclass
class Signals:
    library: list[str] = field(default_factory=list)
    orchestration: list[str] = field(default_factory=list)
    compensating_handlers: list[str] = field(default_factory=list)
    publishes: list[str] = field(default_factory=list)  # from an entry point
    methods: list[Method] = field(default_factory=list)  # every file's, for _entry_points


def _is_remote(receiver: str, types: dict[str, str], feign: set[str]) -> bool:
    name = receiver.removeprefix("this.")
    t = types.get(name, name[:1].upper() + name[1:])
    if "Repository" in t or "Dao" in t:
        return False
    return t in feign or t in _HTTP_TYPES or bool(_REMOTE_TYPE.search(t))


def _not_compensation(receiver: str, types: dict[str, str]) -> bool:
    name = receiver.removeprefix("this.")
    t = types.get(name, "")
    if t and t != "var":
        return bool(_HOUSEKEEPING_TYPE.search(t))
    # Undeclared (or `var`): the last identifier's last word(s), e.g. `readLock`,
    # `permits`, `entityManager.getTransaction()`.
    idents = re.findall(r"[A-Za-z_]\w*", name)
    words = [w.lower() for w in _CAMEL_WORDS.findall(idents[-1])] if idents else []
    if not words:
        return False
    last, last_two = words[-1], "".join(words[-2:])
    return bool({last, last.removesuffix("s"), last_two} & _HOUSEKEEPING_WORDS)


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


def _entry_points(methods: list[Method]) -> set[int]:
    """Indexes of the methods that start work from outside the listeners, service-wide:
    not a listener, and either called by the framework (a web mapping, `@Scheduled`),
    callable from outside with no caller in the service, or called by such a method.

    Calls are matched by method name: an unqualified call to the same file's methods, a
    call on any receiver to every method of that name in the service (so an interface and
    its implementation both count as called). A helper only listeners call, whether a
    `private void emit(...)` beside them or the public methods of a separate publisher
    class, is not an entry point, so a participant that publishes through it doesn't look
    like a saga starter.
    """
    by_name: dict[str, list[int]] = {}
    for i, m in enumerate(methods):
        by_name.setdefault(m.name, []).append(i)
    callers: dict[int, set[int]] = {}
    for i, m in enumerate(methods):
        for r, called in m.calls:
            for j in by_name.get(called, ()):
                if j != i and (r != "this" or methods[j].where == m.where):
                    callers.setdefault(j, set()).add(i)

    def entry(i: int, seen: frozenset[int]) -> bool:
        m = methods[i]
        if m.listener:
            return False
        if m.framework:
            return True
        cs = callers.get(i)
        if not cs:  # nobody in the service calls it: an entry point unless it's private
            return not m.private
        return any(entry(c, seen | {i}) for c in cs - seen)

    return {i for i in range(len(methods)) if entry(i, frozenset())}


def choreography_signals(root: Node, types: dict[str, str], where: str, sig: Signals) -> None:
    """Compensating listeners go straight into `sig`; every method goes into `sig.methods`,
    whose publishes count once `collect` knows the service's entry points."""
    for n in _walk(root):
        if n.type != "method_declaration":
            continue
        annotations = set(_annotations(n))
        listens = annotations & _LISTENERS
        name = _text(n.child_by_field_name("name"))
        body = n.child_by_field_name("body")
        calls = _calls(body)
        if listens:
            subject = _text(n.child_by_field_name("parameters")) + name
            for a in n.children:
                if a.type == "modifiers":
                    subject += _text(a)  # the topic / queue names
            undo = [f"{r}.{m}" for r, m in calls if _UNDO.match(m) and r != "this"]
            if _FAILURE.search(subject) and undo:
                sig.compensating_handlers.append(
                    f"{where}:{_line(n)}: @{sorted(listens)[0]} {name}() undoes "
                    f"{', '.join(dict.fromkeys(undo))}"
                )
        publish = next(
            (
                f"{r}.{m}"
                for r, m in calls
                if m in _PUBLISH_CALLS and _PUBLISHER.search(types.get(r.removeprefix("this."), r))
            ),
            None,
        )
        sig.methods.append(
            Method(
                where=where,
                name=name,
                line=_line(n),
                listener=bool(listens),
                private=_is_private(n),
                framework=bool(annotations & _ALWAYS_ENTRY),
                calls=calls,
                publish=publish,
            )
        )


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
    for i in sorted(_entry_points(sig.methods)):
        m = sig.methods[i]
        if m.publish:
            sig.publishes.append(f"{m.where}:{m.line}: {m.name}() publishes via {m.publish}")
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
