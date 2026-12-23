import os
import json
import uuid
import pika
import redis
from django.core.management.base import BaseCommand
from orders.models import Order
from orders.services import update_order_saga_status

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "127.0.0.1")

def process_checkout_saga_event(payload:dict, redis_client) -> str:
    """
    Updates the order's final status in Checkout based on Saga events.
    Decoupled from the Pika event loop to enable isolated unit testing.
    """
    event_id = payload.get("event_id")
    event_type = payload.get("event_type")
    data = payload.get("data", {})

    is_new_event = redis_client.set(event_id, "processing", nx=True, ex=600)
    if not is_new_event:
        return "DUPLICATE_IGNORED"

    try:
        if event_type == "PaymentApproved":
            order_uuid = uuid.UUID(data["order_id"])
            
            updated = update_order_saga_status(order_uuid, Order.COMPLETED)

            redis_client.setex(event_id, 600, "completed")

            if updated: return "ORDER_COMPLETED"

            return "ORDER_NOT_FOUND"

        if event_type == "StockReservationFailed":
            order_uuid = uuid.UUID(data["order_id"])
            reason = data.get("reason", "Insufficient stock in Saga.")

            updated = update_order_saga_status(order_uuid, Order.FAILED_STOCK, reason)

            redis_client.setex(event_id, 600, "completed")

            if updated: return "ORDER_FAILED_STOCK"

            return "ORDER_NOT_FOUND"

        if event_type == "CompensateStock":
            order_uuid = uuid.UUID(data["order_id"])
            reason = data.get("reason", "Payment refused. Stock compensated")

            updated = update_order_saga_status(order_uuid, Order.FAILED_PAYMENT, reason)

            redis_client.setex(event_id, 600, "completed")

            if updated: return "ORDER_FAILED_PAYMENT"

            return "ORDER_NOT_FOUND"

        redis_client.setex(event_id, 600, "ignored")
        
        return "IGNORED_EVENT"

    except Exception as e:
        redis_client.delete(event_id)
        raise e


class Command(BaseCommand):
    help = "Starts the Checkout Gateway EDA worker to track Saga completion."

    def handle(self, *args, **kwargs):
        redis_client = redis.Redis(host=REDIS_HOST, port=6379, db=0, decode_responses=True)
        connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST, port=5672))
        channel = connection.channel()

        channel.exchange_declare(exchange="ecommerce_events", exchange_type="fanout", durable=True)
        channel.queue_declare(queue="checkout_saga_queue", durable=True)
        channel.queue_bind(exchange="ecommerce_events", queue="checkout_saga_queue")
        channel.basic_qos(prefetch_count=1)

        def callback(ch, method, properties, body):
            payload = json.loads(body)

            try:
                status = process_checkout_saga_event(payload, redis_client)
                self.stdout.write(f"[EDA Checkout] Event {payload.get("event_id")} -> {status}")
                ch.basic_ack(delivery_tag=method.delivery_tag)

            except Exception as e:
                self.stdout.write(self.style.ERROR(f"[CRITICAL ERROR] {str(e)}"))
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

        channel.basic_consume(queue="checkout_saga_queue", on_message_callback=callback)
        self.stdout.write(self.style.SUCCESS("Checkout EDA Worker started..."))
        channel.start_consuming()