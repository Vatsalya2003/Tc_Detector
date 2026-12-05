package demo.shipping;

import org.springframework.kafka.annotation.KafkaListener;

class DeliveryEvents {
    private final ShipmentRepository shipments;

    @KafkaListener(topics = "delivery-failed")
    void onDeliveryFailed(DeliveryFailed event) {
        shipments.cancel(event.shipmentId());   // undo this service's step
    }
}
