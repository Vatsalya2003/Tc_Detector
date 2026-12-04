package demo.warehouse;

import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.core.KafkaTemplate;

class StockEvents {
    private final StockRepository stock;
    private final KafkaTemplate<String, Object> kafka;

    @KafkaListener(topics = "shipment-requested")
    void onShipmentRequested(ShipmentRequested event) {
        stock.reserve(event.shipmentId());
        emit("stock-reserved", new StockReserved(event.shipmentId()));
    }

    // Compensates, but only reacts to events: no label of its own (GUIDELINES.md).
    @KafkaListener(topics = "delivery-failed")
    void onDeliveryFailed(DeliveryFailed event) {
        stock.release(event.shipmentId());
        emit("stock-released", new StockReleased(event.shipmentId()));
    }

    // Publishes, but only listeners call it, so this service still only reacts.
    private void emit(String topic, Object event) {
        kafka.send(topic, event);
    }
}
