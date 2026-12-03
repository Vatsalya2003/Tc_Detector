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
