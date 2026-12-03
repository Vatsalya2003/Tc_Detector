package demo.orders;

import org.springframework.cloud.openfeign.FeignClient;

@FeignClient(name = "payments-service")
interface PaymentsClient {
    String charge(String orderId, long cents);
    void refund(String chargeId);
}
