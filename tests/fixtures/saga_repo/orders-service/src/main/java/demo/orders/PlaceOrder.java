package demo.orders;

class PlaceOrder {
    private final PaymentsClient payments;
    private final InventoryClient inventory;
    private final OrderRepository orders;

    PlaceOrder(PaymentsClient payments, InventoryClient inventory, OrderRepository orders) {
        this.payments = payments;
        this.inventory = inventory;
        this.orders = orders;
    }

    // One business action across payments-service and warehouse-service.
    // If reserving stock fails, the charge is refunded: a compensating step.
    Order place(Order order) {
        String chargeId = payments.charge(order.id(), order.totalCents());
        try {
            inventory.reserve(order.id(), order.sku());
            orders.save(order.confirmed());
        } catch (OutOfStock e) {
            payments.refund(chargeId);
            throw e;
        }
        return order;
    }

    // The same two services with the charge inside the try.
    Order placeExpress(Order order) {
        try {
            String chargeId = payments.charge(order.id(), order.totalCents());
            inventory.reserve(order.id(), order.sku());
            return order;
        } catch (RuntimeException e) {
            compensate(order);
            throw e;
        }
    }

    private void compensate(Order order) {
        orders.save(order.cancelled());
    }
}
