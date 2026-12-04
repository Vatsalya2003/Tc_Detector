"""saga rule: library, orchestration and choreography sagas, one candidate per service."""

from __future__ import annotations

from pathlib import Path

from tc_detector.contracts.candidate import Candidate
from tc_detector.contracts.label import load_labels
from tc_detector.rules.resilience.saga import (
    RULE_CHOREOGRAPHY,
    RULE_LIBRARY,
    RULE_ORCHESTRATION,
    detect,
)

FIXTURE = Path(__file__).parents[2] / "fixtures" / "saga_repo"


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return tmp_path


def _one_service(tmp_path: Path, java: str) -> list[Candidate]:
    repo = _repo(
        tmp_path, {"orders/pom.xml": "<project/>", "orders/src/main/java/demo/A.java": java}
    )
    return detect(repo, "shop", "abc1234")


# --------------------------------------------------------------- the fixture


def test_fixture_candidates_match_its_labels_exactly():
    """Every positive found, no negative fires, each with the expected kind."""
    cands = detect(FIXTURE, "saga-fixture", "0" * 40)
    labelled = {lbl.service for lbl in load_labels(FIXTURE / "labels.json") if lbl.is_tc}
    assert {c.service for c in cands} == labelled
    assert {c.service: c.rule_id for c in cands} == {
        "orders-service": RULE_ORCHESTRATION,
        "shipping-service": RULE_CHOREOGRAPHY,
        "travel-service": RULE_LIBRARY,
    }
    assert all((c.unit, c.file, c.category) == ("service", None, "modularity") for c in cands)
    assert all(Candidate.from_dict(c.to_dict()) == c for c in cands)


def test_orchestration_evidence_names_the_steps_and_the_undo():
    orders = next(
        c for c in detect(FIXTURE, "saga-fixture", "0" * 40) if c.service == "orders-service"
    )
    assert "place() tries inventory.reserve, orders.save; on failure undoes payments.refund" in (
        orders.snippet
    )


# ------------------------------------------------------------- orchestration


def test_the_guidelines_own_example(tmp_path):
    java = """
    class Booking {
        VisitsClient visits; BillingClient billing;
        void book(int petId, int slot, int ownerId, long fee) {
            try { visits.book(petId, slot); billing.charge(ownerId, fee); }
            catch (ChargeFailed e) { visits.cancel(petId, slot); }  // compensation
        }
    }"""
    assert [c.rule_id for c in _one_service(tmp_path, java)] == [RULE_ORCHESTRATION]


def test_one_step_and_its_own_cancel_is_not_a_saga(tmp_path):
    """Arguments like order.id() are not steps, so this is one step, not two."""
    java = """
    class A {
        PaymentsClient payments;
        void pay(Order order) {
            try { payments.charge(order.id(), order.total()); }
            catch (RuntimeException e) { payments.cancel(order.id()); }
        }
    }"""
    assert _one_service(tmp_path, java) == []


def test_steps_without_an_undo_are_not_a_saga(tmp_path):
    java = """
    class A {
        CustomersClient customers; VisitsClient visits;
        Details get(int id) {
            try { return new Details(customers.find(id), visits.find(id)); }
            catch (RuntimeException e) { return Details.empty(); }
        }
    }"""
    assert _one_service(tmp_path, java) == []


def test_a_local_transaction_rollback_is_not_compensation(tmp_path):
    java = """
    class A {
        PaymentsClient payments; OrderRepository orders; Transaction tx;
        void place(Order o) {
            try { orders.save(o); payments.charge(o); }
            catch (RuntimeException e) { tx.rollback(); }
        }
    }"""
    assert _one_service(tmp_path, java) == []


def test_local_steps_only_are_not_a_saga(tmp_path):
    java = """
    class A {
        OrderRepository orders; AuditRepository audit;
        void place(Order o) {
            try { orders.save(o); audit.record(o); }
            catch (RuntimeException e) { orders.delete(o); }
        }
    }"""
    assert _one_service(tmp_path, java) == []


# ----------------------------------------------------------------- libraries


def test_eventuate_and_temporal_sagas(tmp_path):
    eventuate = """
    import io.eventuate.tram.sagas.orchestration.SagaDefinition;
    import io.eventuate.tram.sagas.simpledsl.SimpleSaga;
    class CreateOrderSaga implements SimpleSaga<OrderData> {
        SagaDefinition<OrderData> def = step().invokeParticipant(this::reserve)
            .withCompensation(this::release).build();
    }"""
    temporal = """
    import io.temporal.workflow.Saga;
    class TripWorkflowImpl {
        void book() { Saga saga = new Saga(new Saga.Options.Builder().build());
                      saga.addCompensation(hotels::cancel); }
    }"""
    for java in (eventuate, temporal):
        sub = tmp_path / str(len(java))
        assert [c.rule_id for c in _one_service(sub, java)] == [RULE_LIBRARY]


def test_a_saga_annotation_needs_the_library_import_and_no_comment(tmp_path):
    no_import = "@Saga\nclass TripSaga { }"
    commented = "import org.axonframework.modelling.saga.StartSaga;\n// @StartSaga\nclass A { }"
    assert _one_service(tmp_path / "a", no_import) == []
    assert _one_service(tmp_path / "b", commented) == []


# --------------------------------------------------------------- choreography


def test_a_compensating_listener_alone_is_a_participant_not_a_starter(tmp_path):
    java = """
    import org.springframework.kafka.annotation.KafkaListener;
    class A {
        StockRepository stock;
        @KafkaListener(topics = "payment-failed")
        void onPaymentFailed(PaymentFailed e) { stock.release(e.orderId()); }
    }"""
    assert _one_service(tmp_path, java) == []


# ------------------------------------- false positives from the #53 review (Abhi)


def test_a_participant_publishing_through_a_private_helper_is_not_a_starter(tmp_path):
    java = """
    import org.springframework.kafka.annotation.KafkaListener;
    class A {
        StockRepository stock; KafkaTemplate<String, Object> kafka;
        @KafkaListener(topics = "order-placed")
        void onPlaced(OrderPlaced e) { stock.reserve(e.id()); emit("reserved", e); }
        @KafkaListener(topics = "delivery-failed")
        void onFailed(DeliveryFailed e) { stock.release(e.id()); emit("released", e); }
        private void emit(String topic, Object e) { kafka.send(topic, e); }
    }"""
    assert _one_service(tmp_path, java) == []


def test_a_helper_called_from_an_entry_point_still_starts_flows(tmp_path):
    java = """
    import org.springframework.kafka.annotation.KafkaListener;
    class A {
        ShipmentRepository shipments; KafkaTemplate<String, Object> kafka;
        public Shipment request(Shipment s) { shipments.save(s); emit("requested", s); return s; }
        @KafkaListener(topics = "delivery-failed")
        void onFailed(DeliveryFailed e) { shipments.cancel(e.id()); }
        private void emit(String topic, Object e) { kafka.send(topic, e); }
    }"""
    assert [c.rule_id for c in _one_service(tmp_path, java)] == [RULE_CHOREOGRAPHY]


def test_releasing_a_lock_in_a_catch_is_not_compensation(tmp_path):
    java = """
    class A {
        PaymentsClient payments; OrderRepository orders; Semaphore permits;
        void settle(Order o) {
            permits.acquire();
            try { payments.charge(o.id(), o.total()); orders.save(o); }
            catch (RuntimeException e) { permits.release(); throw e; }
        }
    }"""
    assert _one_service(tmp_path, java) == []


def test_cancelling_a_future_on_timeout_is_not_compensation(tmp_path):
    java = """
    class A {
        AuditRepository audit; PricingClient pricing;
        double adjust(Order o, Future<Double> f) {
            try { audit.record(o.id()); return pricing.adjust(f.get(2, SECONDS)); }
            catch (TimeoutException e) { f.cancel(true); return 0; }
        }
    }"""
    assert _one_service(tmp_path, java) == []


# ----------------------------- second #53 review (Abhi): entry points across files

_LISTENING = """
import org.springframework.kafka.annotation.KafkaListener;
class StockEvents {
    StockRepository stock; StockEventPublisher publisher;
    @KafkaListener(topics = "shipment-requested")
    void onRequested(ShipmentRequested e) { stock.reserve(e.id()); publisher.stockReserved(e.id());
    }
    @KafkaListener(topics = "delivery-failed")
    void onFailed(DeliveryFailed e) { stock.release(e.id()); publisher.stockReleased(e.id()); }
}"""

_PUBLISHER_CLASS = """
class StockEventPublisher {
    KafkaTemplate<String, Object> kafka;
    public void stockReserved(String id) { kafka.send("stock-reserved", id); }
    public void stockReleased(String id) { kafka.send("stock-released", id); }
}"""


def _service(tmp_path: Path, files: dict[str, str]) -> list[Candidate]:
    java = {f"orders/src/main/java/demo/{name}.java": text for name, text in files.items()}
    return detect(_repo(tmp_path, {"orders/pom.xml": "<project/>", **java}), "shop", "abc1234")


def test_a_participant_publishing_through_a_separate_publisher_class_is_not_a_starter(tmp_path):
    files = {"StockEvents": _LISTENING, "StockEventPublisher": _PUBLISHER_CLASS}
    assert _service(tmp_path, files) == []


def test_a_publisher_interface_and_its_implementation_are_both_only_called_by_listeners(
    tmp_path,
):
    files = {
        "StockEvents": _LISTENING,
        "StockEventPublisher": """
        interface StockEventPublisher {
            void stockReserved(String id);
            void stockReleased(String id);
        }""",
        "KafkaStockEventPublisher": """
        class KafkaStockEventPublisher implements StockEventPublisher {
            KafkaTemplate<String, Object> kafka;
            public void stockReserved(String id) { kafka.send("stock-reserved", id); }
            public void stockReleased(String id) { kafka.send("stock-released", id); }
        }""",
    }
    assert _service(tmp_path, files) == []


def test_a_controller_publishing_through_the_publisher_class_starts_flows(tmp_path):
    files = {
        "StockEvents": _LISTENING,
        "StockEventPublisher": _PUBLISHER_CLASS,
        "StockController": """
        class StockController {
            StockRepository stock; StockEventPublisher publisher;
            public void restock(String id) { stock.add(id); publisher.stockReserved(id); }
        }""",
    }
    cands = _service(tmp_path, files)
    assert [c.rule_id for c in cands] == [RULE_CHOREOGRAPHY]
    assert "StockEventPublisher.java:4: stockReserved() publishes via kafka.send" in (
        cands[0].snippet
    )


def test_a_web_mapping_is_an_entry_point_even_if_a_listener_calls_the_same_name(tmp_path):
    """Calls are matched by name, so a listener's `stock.reserve(..)` looks like a call to
    the controller's `reserve()`. The mapping annotation keeps it an entry point."""
    files = {
        "StockEvents": _LISTENING,
        "StockController": """
        class StockController {
            KafkaTemplate<String, Object> kafka;
            @PostMapping("/reserve")
            public void reserve(String id) { kafka.send("stock-reserved", id); }
        }""",
    }
    assert [c.rule_id for c in _service(tmp_path, files)] == [RULE_CHOREOGRAPHY]


def test_housekeeping_is_judged_by_the_declared_type_not_name_fragments(tmp_path):
    """`parkingPermitClient` contains "permit", but it's a remote step and its cancel is
    an undo; an undeclared `readLock` is still judged by its name."""
    permit_client = """
    class A {
        ParkingPermitClient parkingPermitClient; BillingClient billing;
        void book(Booking b) {
            try { parkingPermitClient.reserve(b.slot()); billing.charge(b.fee()); }
            catch (RuntimeException e) { parkingPermitClient.cancel(b.slot()); }
        }
    }"""
    read_lock = """
    class A extends Locked {
        PaymentsClient payments; OrderRepository orders;
        void settle(Order o) {
            try { readLock.lock(); payments.charge(o.id()); orders.save(o); }
            catch (RuntimeException e) { readLock.release(); throw e; }
        }
    }"""
    assert [c.rule_id for c in _one_service(tmp_path / "a", permit_client)] == [RULE_ORCHESTRATION]
    assert _one_service(tmp_path / "b", read_lock) == []


def test_main_names_the_repo_from_targets_yaml(tmp_path, monkeypatch, capsys):
    from tc_detector.rules.resilience.saga import main

    folder = tmp_path / "targets" / "course" / "week6"
    _repo(folder, {"travel/pom.xml": "<project/>"})
    (folder / "travel/src/main/java/T.java").parent.mkdir(parents=True)
    (folder / "travel/src/main/java/T.java").write_text(
        "import org.axonframework.spring.stereotype.Saga;\n@Saga\nclass T { }\n", encoding="utf-8"
    )
    (tmp_path / "targets.yaml").write_text(
        "targets:\n  - name: course\n    commit: abc1234\n    path: week6\n    role: dev\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    assert main([str(folder)]) == 0
    assert '"repo": "course"' in capsys.readouterr().out
