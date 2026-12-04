package demo.rewards;

import org.springframework.kafka.core.KafkaTemplate;

// Publishes, but only the listeners in RewardEvents call it, so this service still only
// reacts: a separate publisher class is not an entry point.
public class RewardEventPublisher {
    private final KafkaTemplate<String, Object> kafka;

    public void pointsAwarded(String customerId) {
        kafka.send("points-awarded", new PointsAwarded(customerId));
    }

    public void pointsReversed(String customerId) {
        kafka.send("points-reversed", new PointsReversed(customerId));
    }
}
