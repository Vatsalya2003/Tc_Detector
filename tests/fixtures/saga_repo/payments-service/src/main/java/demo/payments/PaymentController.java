package demo.payments;

import org.springframework.transaction.annotation.Transactional;

class PaymentController {
    private final PaymentRepository payments;
    private final LedgerRepository ledger;
    private final TransactionManager transaction;

    @Transactional
    String charge(String orderId, long cents) {
        try {
            payments.save(new Payment(orderId, cents));
            ledger.post(orderId, cents);
        } catch (RuntimeException e) {
            transaction.rollback();   // a local rollback, not a compensation
            throw e;
        }
        return orderId;
    }

    void refund(String chargeId) {
        payments.deleteById(chargeId);
    }
}
