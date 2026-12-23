from uuid import UUID
from django.db import transaction
from .models import NotificationLog

def dispatch_notification(order_id:UUID, notification_type:str, channel_mode:str, message:str) -> tuple[NotificationLog, bool]:
    """
    Records the notification dispatch idempotently in the database.
    Returns (instance, created_bool).
    """
    with transaction.atomic():
        defaults = {
            "channel_mode": channel_mode,
            "message": message
        }
        
        log, created = NotificationLog.objects.get_or_create(
            order_id = order_id,
            notification_type = notification_type, 
            defaults = defaults
        )

        return log, created