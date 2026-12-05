package demo.orders;

import org.springframework.cloud.openfeign.FeignClient;

@FeignClient(name = "warehouse-service")
interface InventoryClient {
    void reserve(String orderId, String sku);
}
