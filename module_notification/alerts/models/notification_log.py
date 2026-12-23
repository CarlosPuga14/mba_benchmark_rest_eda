from django.db import models

class NotificationLog(models.Model):
    
    TYPE_CHOICES = [
        (TYPE_SUCCESS := "ORDER_CONFIRMED", "Confirmação de Pedido"),
        (TYPE_FAILURE := "ORDER_FAILED", "Aviso de Falha/Cancelamento")
    ]

    CHANNEL_CHOICES = [
        (CHANNEL_REST := "REST", "Síncrono (REST)"),
        (CHANNEL_EDA := "EDA", "Assíncrono (EDA)")
    ]

    order_id = models.UUIDField()
    notification_type = models.CharField(max_length=25, choices=TYPE_CHOICES)
    channel_mode = models.CharField(max_length=10, choices=CHANNEL_CHOICES)
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # ensures idempotency on database for each order + notification type
        unique_together = ("order_id", "notification_type")

    def __str__(self):
        return f"[{self.channel_mode} Order {self.order_id} - {self.notification_type}]"