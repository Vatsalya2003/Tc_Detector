package demo.pricing;

import java.util.concurrent.Future;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeoutException;

import static java.util.concurrent.TimeUnit.SECONDS;

class PriceAdjuster {
    private final PaymentsClient payments;
    private final PricingClient pricing;
    private final OrderRepository orders;
    private final AuditRepository audit;
    private final Semaphore permits = new Semaphore(4);

    // Two steps, but the catch only releases a permit: housekeeping, not compensation.
    void settle(Order o) throws InterruptedException {
        permits.acquire();
        try {
            payments.charge(o.id(), o.totalCents());
            orders.save(o);
        } catch (RuntimeException e) {
            permits.release();
            throw e;
        }
    }

    // Two steps, but the catch only cancels a future that sits in an argument.
    double adjust(Order o, Future<Double> f) throws Exception {
        try {
            audit.record(o.id());
            return pricing.adjust(f.get(2, SECONDS));
        } catch (TimeoutException e) {
            f.cancel(true);
            return o.price();
        }
    }
}
