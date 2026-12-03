package demo.reports;

// @Saga  <- commented out: must not count
class ReportBuilder {
    private final OrdersClient ordersClient;
    private final PaymentsClient paymentsClient;
    private static final org.slf4j.Logger log = null;

    // Read-only calls to two services; the catch only logs (like PetClinic's api-gateway).
    Report build(String id) {
        try {
            Orders o = ordersClient.find(id);
            Payments p = paymentsClient.find(id);
            return new Report(o, p);
        } catch (RuntimeException e) {
            log.warn("report failed", e);
            return Report.empty();
        }
    }
}
