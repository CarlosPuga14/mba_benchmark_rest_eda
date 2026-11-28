from django.http import HttpRequest
from ninja import NinjaAPI
from orders.models import Order
from orders.services import execute_synchronous_checkout, initiate_asynchronous_checkout
from .schemas import CheckoutRequest, CheckoutResponse

api = NinjaAPI(title="Gateway Checkout - Benchmark REST Vs EDA")


@api.post("/sincrono", response={
    200:CheckoutResponse, 
    400:CheckoutResponse,
    402:CheckoutResponse,
    504:CheckoutResponse
})
def synchronous_checkout_endpoint(request:HttpRequest, payload:CheckoutRequest):
    order = execute_synchronous_checkout(
        sku=payload.sku,
        quantity=payload.quantity,
        amount=payload.amount,
        simulate_delay_ms=payload.simulate_delay_ms,
        force_decline=payload.force_decline
    )

    response = {
        "order_id": order.id,
        "status": order.status
    }

    if order.status == Order.COMPLETED:
        response["message"] = "Synchronous checkout completed successfully."
        
        return 200, response

    if order.status == Order.FAILED_STOCK:
        response["message"] = order.failure_reason or "Stock reservation failed."

        return 400, response

    if order.status == Order.FAILED_PAYMENT:
        response["message"] = order.failure_reason or "Payment Refused"

        return 402, response

    response["message"] = order.failure_reason or "Payment Timeout/Failure (Orphaned Inventory)"

    return 504, response


@api.post("/assincrono", response={202:CheckoutResponse})
def asynchronous_checkout_endpoint(request:HttpRequest, payload:CheckoutRequest):
    order = initiate_asynchronous_checkout(
        sku=payload.sku,
        quantity=payload.quantity,
        amount=payload.amount,
        simulate_delay_ms=payload.simulate_delay_ms,
        force_decline=payload.force_decline
    )

    response = { 
        "order_id": order.id,
        "status": order.status,
        "message": "Order received and queued for processing (Saga)."
    }

    return 202, response