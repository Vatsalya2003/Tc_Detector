package demo.shipping;

import org.springframework.kafka.core.KafkaTemplate;

class ShipmentController {
    private final KafkaTemplate<String, Object> kafkaTemplate;
    private final ShipmentRepository shipments;

    // Started by an HTTP request: the first event of the saga.
    Shipment request(Shipment s) {
        shipments.save(s);
        kafkaTemplate.send("shipment-requested", new ShipmentRequested(s.id()));
        return s;
    }
}
