package demo.rewards;

import org.springframework.kafka.annotation.KafkaListener;

class RewardEvents {
    private final PointsRepository points;
    private final RewardEventPublisher publisher;

    @KafkaListener(topics = "order-placed")
    void onOrderPlaced(OrderPlaced event) {
        points.award(event.customerId(), event.totalCents());
        publisher.pointsAwarded(event.customerId());
    }

    // Compensates, but only reacts to events: no label of its own (GUIDELINES.md).
    @KafkaListener(topics = "payment-failed")
    void onPaymentFailed(PaymentFailed event) {
        points.reverse(event.customerId(), event.totalCents());
        publisher.pointsReversed(event.customerId());
    }
}
