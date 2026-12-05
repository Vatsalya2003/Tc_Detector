package demo.travel;

import org.axonframework.modelling.saga.SagaEventHandler;
import org.axonframework.modelling.saga.StartSaga;
import org.axonframework.spring.stereotype.Saga;

@Saga
class TripSaga {
    @StartSaga
    @SagaEventHandler(associationProperty = "tripId")
    void on(TripBooked event) { }

    @SagaEventHandler(associationProperty = "tripId")
    void on(HotelBookingFailed event) { }
}
