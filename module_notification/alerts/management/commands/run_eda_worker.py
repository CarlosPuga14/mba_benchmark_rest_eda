import os
import json 
import uuid 
import pika 
import redis 

from django.core.management.base import BaseCommand
from alerts.models import NotificationLog
from alerts.services import dispatch_notification

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "127.0.0.1")

def process_notification_event(payload:dict, redis_client) -> str:
    """
    Processes final Saga events to trigger customer notifications.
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

            message = "Pedido aprovado e em preparação"
            dispatch_notification(order_uuid, NotificationLog.TYPE_SUCCESS, NotificationLog.CHANNEL_EDA, message)

            redis_client.setex(event_id, 600, "completed")

            return "SUCCESS_NOTIFICATION_SENT"

        elif event_type in ["FailureReserveStock", "CompensateStock"]:
            order_uuid = uuid.UUID(data["order_id"])
            reason = data.get("reason", "não foi possível concluir seu pedido.")

            dispatch_notification(order_uuid, NotificationLog.TYPE_FAILURE, NotificationLog.CHANNEL_EDA, f"Pedido cancelado {reason}")

            redis_client.setex(event_id, 600, "completed")
            
            return "FAILURE_NOTIFICATION_SENT"

        redis_client.setex(event_id, 600, "ignored")

        return "IGNORED_EVENT"

    except Exception as e:
        redis_client.delete(event_id)

        raise e

class Command(BaseCommand):
    help = "Starts the Notification module's EDA worker (RabbitMQ + Redis)"

    def handle(self, *args, **kwargs):
        redis_client = redis.Redis(host=REDIS_HOST, port="6379", db=0, decode_responses=True)
        connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST, port=5672))
        channel = connection.channel()

        channel.exchange_declare(exchange="ecommerce_events", exchange_type="fanout", durable=True)
        channel.queue_declare(queue="notification_queue", durable=True)
        channel.queue_bind(exchange="ecommerce_events", queue="notification_queue")
        channel.basic_qos(prefetch_count=1)

        def callback(ch, method, properties, body):
            payload = json.loads(body)

            try:
                status = process_notification_event(payload, redis_client)
                self.stdout.write(f"[EDA Notification] Event {payload.get("event_id")} -> {str(status)}")
                ch.basic_ack(delivery_tag=method.delivery_tag)

            except Exception as e:
                self.stdout.write(self.style.ERROR(f"[CRITICAL ERROR] {str(e)}"))
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

        channel.basic_consume(queue="notification_queue", on_message_callback=callback)
        self.stdout.write(self.style.SUCCESS("Notification EDA Worker started..."))
        channel.start_consuming()