# Notification Microservice (module_notification)
Line-by-line technical documentation for the customer notification microservice, built to close the end-to-end checkout pipeline (Checkout -> Storage -> Payment -> Notification) in the REST vs. EDA benchmark (MBA in Software Engineering — USP/Esalq).
---
## 1. Overview and Configuration (config/)
* config/settings.py
* ALLOWED_HOSTS = ["*"]: Enables internal container-to-container HTTP communication within the net_checkout Docker network.
* INSTALLED_APPS: Registers the local 'alerts' application to enable ORM mapping and custom management commands.
* DATABASES['default']: Uses local SQLite storage (db.sqlite3) inside the container to isolate notification logs without adding unnecessary database container overhead.
* config/urls.py
* urlpatterns: Maps path("api/notification/", api.urls) to expose the synchronous Django Ninja router.
---
## 2. Persistence Layer (alerts/models/)
### alerts/models/__init__.py
* Exports NotificationLog in __all__ at the alerts.models package level for automatic migration discovery.
### alerts/models/notification_log.py
* class NotificationLog(models.Model): Records dispatched customer alerts and enforces database-level idempotency.
* Notification Types (TYPE_CHOICES): ORDER_CONFIRMED (purchase approved) and ORDER_FAILED (stock shortage or payment rejection).
* Channel Modes (CHANNEL_CHOICES): REST (Synchronous HTTP) and EDA (Asynchronous Event Consumer).
* order_id = models.UUIDField(): Distributed order identifier.
* notification_type, channel_mode, message, created_at: Metadata fields capturing notification payload and dispatch timestamp.
* class Meta: unique_together = ("order_id", "notification_type"): Composite unique constraint guaranteeing that an order never receives duplicate confirmation or cancellation alerts.
---
## 3. Business Logic Layer (alerts/services.py)
### def dispatch_notification(order_id: UUID, notification_type: str, channel_mode: str, message: str) -> tuple[NotificationLog, bool]
* Atomic Idempotency: Executes inside with transaction.atomic(): using NotificationLog.objects.get_or_create(...).
* Return Behavior: If a notification for the given (order_id, notification_type) pair does not exist, persists the record and returns (log, True). If it already exists, returns the existing record and False without duplicating entries.
---
## 4. Synchronous Entry Point — REST (alerts/api/)
### alerts/api/schemas.py
* class NotificationRequest(Schema): Pydantic input contract validating order_id: UUID, notification_type: str, and message: str.
* class NotificationResponse(Schema): Pydantic output contract standardizing status: str, created: bool, and message: str.
### alerts/api/rest_api.py
* @api.post("/send", response={200: NotificationResponse, 400: NotificationResponse}):
* def send_notification_endpoint(request: HttpRequest, payload: NotificationRequest): Validates notification_type against {ORDER_CONFIRMED, ORDER_FAILED} (returning HTTP 400 if invalid), invokes dispatch_notification with channel_mode=NotificationLog.CHANNEL_REST, and returns HTTP 200.
---
## 5. Asynchronous Entry Point — EDA (alerts/management/commands/run_eda_worker.py)
### def process_notification_event(payload: dict, redis_client) -> str
Decoupled event processor listening to terminal Saga outcomes:
* Atomic Idempotency Filter (is_new_event = redis_client.set(event_id, "processing", nx=True, ex=600)): Atomically checks and locks the event_id in Redis for 600 seconds. Returns "DUPLICATE_IGNORED" if already seen.
* Success Event Routing (PagamentoAprovado): Dispatches ORDER_CONFIRMED via dispatch_notification (channel_mode=EDA) and returns "SUCCESS_NOTIFICATION_SENT".
* Failure Event Routing (FalhaReservaEstoque or CompensarEstoque): Dispatches ORDER_FAILED with the failure reason and returns "FAILURE_NOTIFICATION_SENT".
* Intermediate Events (PedidoCriado, EstoqueReservado): Marks as "ignored" in Redis and returns "IGNORED_EVENT".
* Critical Failure Recovery: Deletes the Redis lock (redis_client.delete(event_id)) upon unexpected exceptions so the broker can safely requeue the message.
### class Command(BaseCommand)
* CLI entry point (python manage.py run_eda_worker). Reads RABBITMQ_HOST and REDIS_HOST from environment variables, binds durable queue notification_queue to the ecommerce_events fanout exchange with prefetch_count=1, and manages manual basic_ack / basic_nack.
---
## 6. Automated Test Suite (alerts/tests/)
To execute all 10 automated tests, run python manage.py test:
### alerts/tests/test_rest_api.py (class NotificationRestApiTests)
* test_send_success_notification_rest: Sends ORDER_CONFIRMED; asserts HTTP 200, created=True, and database persistence.
* test_send_failure_notification_rest: Sends ORDER_FAILED; asserts HTTP 200 and CHANNEL_REST persistence.
* test_send_notification_idempotency_same_order_and_type: Sends two identical POST requests; asserts the first returns created=True, the second returns created=False, and only 1 row exists in the database.
* test_send_notification_invalid_type_returns_400: Sends an unrecognized notification_type; asserts HTTP 400 (INVALID_TYPE) and zero database writes.
### alerts/tests/test_eda_worker.py (class NotificationEdaWorkerTests)
* test_eda_pagamento_aprovado_sends_success_notification: Processes PagamentoAprovado; asserts "SUCCESS_NOTIFICATION_SENT" and ORDER_CONFIRMED persistence.
* test_eda_falha_reserva_estoque_sends_failure_notification: Processes FalhaReservaEstoque; asserts "FAILURE_NOTIFICATION_SENT" and ORDER_FAILED persistence.
* test_eda_compensar_estoque_sends_failure_notification: Processes CompensarEstoque; asserts "FAILURE_NOTIFICATION_SENT" with rejection reason recorded.
* test_eda_ignores_intermediate_events: Sends PedidoCriado; asserts "IGNORED_EVENT" and zero database writes.
* test_eda_idempotency_blocks_duplicate_event: Configures mock_redis.set.return_value = False; asserts "DUPLICATE_IGNORED" and zero database writes.
* test_eda_critical_error_deletes_redis_lock: Sends malformed order_id raising ValueError; asserts redis_client.delete(event_id) is called before exception propagation.
---
## 7. Containerization & Environment Variables
* Configured via os.getenv in run_eda_worker.py (RABBITMQ_HOST, REDIS_HOST) and ALLOWED_HOSTS = ["*"] in config/settings.py to operate inside the net_checkout and net_eventos Docker networks.
