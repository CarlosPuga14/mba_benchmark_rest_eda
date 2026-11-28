import uuid 
from django.db import models 


class Order(models.Model):
    MODE_CHOICES = [
        (MODE_REST := "REST", "Síncrono (REST)"),
        (MODE_EDA := "EDA", "Assíncrono (EDA)")
    ]

    STATUS_CHOICES = [
        (PENDING := "PENDING", "Pendente (Aguardando Saga)"),
        (COMPLETED := "COMPLETED", "Concluído"),
        (FAILED_STOCK := "FAILED_STOCK", "Falha no Estoque"),
        (FAILED_PAYMENT := "FAILED_PAYMENT", "Falha no Pagamento"),
        (TIMEOUT_ORPHAN := "TIMEOUT_ORPHAN", "Timeou/Queda (Estoque Órfão no RST)")
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sku = models.CharField(max_length=50)
    quantity = models.IntegerField(default=1)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    architecture_mode = models.CharField(max_length=10, choices=MODE_CHOICES)
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default=PENDING)
    failure_reason = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    def __str__(self):
        return f"Order {self.id} [{self.architecture_mode} - {self.status}]"