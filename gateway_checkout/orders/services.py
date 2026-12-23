import os
import json 
import uuid
from decimal import Decimal
import pika
import requests
from django.db import transaction
from .models import Order

STORAGE_REST_URL = os.getenv("STORAGE_REST_URL", "http://127.0.0")
PAYMENT_REST_URL = os.getenv("PAYMENT_REST_URL", "http://127.0.0")
NOTIFICATION_REST_URL = os.getenv("NOTIFICATION_REST_URL", "http://127.0.0")
REST_TIMEOUT_SECONDS = 2.0


def execute_synchronous_checkout(sku:str, quantity:int, amount:Decimal, simulate_delay_ms:int=0, force_decline:bool=False) -> Order:
    """
    Orchestrates the synchronous (REST) checkout using blocking calls and a timeout of 2.0s.
    Demonstrates cascading failures and orphaned data under Payment service latency or outages.
    """
    order = Order.objects.create(
        sku=sku,
        quantity=quantity,
        amount=amount,
        architecture_mode = Order.MODE_REST,
        status=Order.PENDING
    )

    # calling stock 
    try:
        payload = {
            "order_id": str(order.id),
            "sku": sku,
            "quantity": quantity
        }

        storage_resp = requests.post(STORAGE_REST_URL, json=payload, timeout=REST_TIMEOUT_SECONDS)

        if storage_resp.status_code != 200:
            order.status = Order.FAILED_STOCK
            order.failure_reason = storage_resp.json().get("message", "Stock reservation failed.")
            order.save()

            return order

    except requests.RequestException as e:
        order.status = Order.FAILED_STOCK
        order.failure_reason = f"Communication failure with Stock: {str(e)}"
        order.save()

        return order

    # calling payment
    try:
        payload = {
            "order_id": str(order.id),
            "amount": str(amount),
            "simulate_delay_ms": simulate_delay_ms,
            "force_decline": force_decline
        }

        payment_resp = requests.post(PAYMENT_REST_URL, json=payload, timeout=REST_TIMEOUT_SECONDS)

        if payment_resp.status_code == 200:
            # calling notification
            try: 
                notifciation_payload = {
                    "order_id": str(order.id),
                    "notification_type": "ORDER_CONFIRMED",
                    "message": "Order confirmed through synchronous checkout"
                }
                requests.post(NOTIFICATION_REST_URL, json=notifciation_payload, timeout=REST_TIMEOUT_SECONDS)

            except requests.RequestException:
                # failure in notification does not roll back an already paid purchase; processing continues
                pass

            order.status = Order.COMPLETED
            order.save()

            return order

        else:
            order.status = Order.FAILED_PAYMENT
            order.failure_reason = payment_resp.json().get("message", "Payment Refused")
            order.save()

            return order 

    except requests.RequestException as e:
        order.status = Order.TIMEOUT_ORPHAN
        order.failure_reason = f"Payment Timeout/Failure (Orphaned Stock)"
        order.save()

        return order 


def initiate_asynchronous_checkout(sku:str, quantity:int, amount:Decimal, simulate_delay_ms:int=0, force_decline:bool=False, channel=None) -> Order:
    """
    Initiates the asynchronous Saga (EDA): persists the order with PENDING status,
    publishes PedidoCriado to the Fanout exchange, and immediately returns control to the caller.
    """
    order = Order.objects.create(
        sku=sku, 
        quantity=quantity, 
        amount=amount,
        architecture_mode=Order.MODE_EDA,
        status=Order.PENDING
    )

    event_payload = {
        "event_id": str(uuid.uuid4()),
        "event_type": "OrderCreated",
        "data": { 
            "order_id": str(order.id),
            "sku": sku,
            "quantity": quantity,
            "amount": str(amount),
            "simulate_delay_ms": simulate_delay_ms,
            "force_decline": force_decline
        }
    }

    close_after = False
    if channel is None:
        connection = pika.BlockingConnection(pika.ConnectionParameters(host="127.0.0.1", port=5672))
        channel = connection.channel()
        channel.exchange_declare(exchange="ecommerce_events", exchange_type="fanout", durable=True)
        close_after = True

    channel.basic_publish(exchange="ecommerce_events", routing_key="", body=json.dumps(event_payload), properties=pika.BasicProperties(delivery_mode=2))

    if close_after:
        connection.close()

    return order


def update_order_saga_status(order_id:uuid.UUID, new_status:str, reason:str|None=None) -> bool:
    """
    Updates the order's final state when Saga response events are received.
    """    
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(id=order_id).first()

        if not order:
            return False

        order.status = new_status

        if reason:
            order.failure_reason = reason

        order.save()

        return True