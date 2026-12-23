# Gateway Checkout Microservice (gateway_checkout)
Line-by-line technical documentation for the edge orchestrator microservice, built to execute and compare synchronous (REST) and asynchronous (EDA) checkout workflows in the REST vs. EDA benchmark (MBA in Software Engineering — USP/Esalq).
---
## 1. Overview and Configuration (config/)
* config/settings.py
* ALLOWED_HOSTS = ["*"]: Enables incoming HTTP traffic from external load generators (Locust) and Docker networks.
* INSTALLED_APPS: Registers the local 'orders' application to enable ORM mapping and custom management commands.
* DATABASES['default']: Configures django.db.backends.postgresql using os.getenv (DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT), defaulting to db_checkout on 127.0.0.1:5432 (postgres-checkout container) to enforce the Database-per-Service pattern.
* config/urls.py
* urlpatterns: Maps path("api/checkout/", api.urls) to expose the edge Django Ninja router.
---
## 2. Persistence Layer (orders/models/)
### orders/models/__init__.py
* Exports Order in __all__ at the orders.models package level so Django's migration engine discovers the entity automatically.
### orders/models/order.py
* class Order(models.Model): Tracks order lifecycle, architectural paradigm, and granular failure states to quantify logical inconsistency rates (Metric 2) after chaos experiments.
* Architecture Modes (MODE_CHOICES): REST (Synchronous) and EDA (Asynchronous).
* Order States (STATUS_CHOICES):
* PENDING: Initial state for asynchronous orders awaiting Saga resolution.
* COMPLETED: Checkout successfully finalized across inventory, payment, and notification.
* FAILED_STOCK: Rejected due to insufficient stock or inventory service unavailability.
* FAILED_PAYMENT: Payment declined (or compensated via Saga rollback in EDA).
* TIMEOUT_ORPHAN: Critical REST inconsistency state where inventory was reserved, but payment timed out (> 2.0s) or crashed (docker stop), leaving orphaned stock.
* id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False): Auto-generates a distributed UUID upon creation without database round-trip dependencies.
* sku, quantity, amount: Captures product SKU, requested units, and exact Decimal monetary value.
* failure_reason = models.CharField(...): Logs detailed error diagnostics for post-experiment auditing.
* created_at / updated_at: Automatic timestamps for end-to-end latency and MTTR analysis.
---
## 3. Orchestration & Business Logic Layer (orders/services.py)
### Configuration Constants
* STORAGE_REST_URL: Loaded via os.getenv("STORAGE_REST_URL", "http://127.0.0.1:8001/api/storage/reserve").
* PAYMENT_REST_URL: Loaded via os.getenv("PAYMENT_REST_URL", "http://127.0.0.1:8002/api/payment/pay").
* NOTIFICATION_REST_URL: Loaded via os.getenv("NOTIFICATION_REST_URL", "http://127.0.0.1:8003/api/notification/send").
* REST_TIMEOUT_SECONDS = 2.0: Strict blocking timeout enforced across synchronous HTTP calls as defined in the research methodology.
### def execute_synchronous_checkout(...) -> Order
Executes the blocking 3-step REST workflow:
* Order Initialization: Creates an Order record with architecture_mode=Order.MODE_REST and status=Order.STATUS_PENDING.
* Step 1 (Storage Call): Sends POST via requests.post(..., timeout=2.0). If HTTP status != 200 or requests.RequestException occurs, marks the order as FAILED_STOCK and returns immediately.
* Step 2 (Payment Call): Sends POST via requests.post(..., timeout=2.0) with str(amount) and optional chaos parameters (simulate_delay_ms, force_decline).
* Payment Decline Path: On non-200 (e.g., HTTP 402), updates order to FAILED_PAYMENT (exposing lack of automatic rollback in naive REST).
* Chaos Timeout/Crash Path: On requests.RequestException (Chaos Scenario A timeout > 2.0s or Chaos Scenario B container crash), marks order as TIMEOUT_ORPHAN to record orphaned inventory state.
* Step 3 (Notification Call): Upon HTTP 200 from Payment, sends a POST request to NOTIFICATION_REST_URL with notification_type="ORDER_CONFIRMED". Network exceptions on this final notification step are caught silently (pass) so an already paid order is not marked as failed, updating the order to COMPLETED.
### def initiate_asynchronous_checkout(..., channel=None) -> Order
Initiates the non-blocking EDA Saga workflow:
* Order Initialization: Creates an Order record with architecture_mode=Order.MODE_EDA and status=Order.STATUS_PENDING.
* Event Serialization: Constructs event_payload with a unique event_id (UUID), event_type="PedidoCriado", and serialized string representations (str(order.id), str(amount)) inside data.
* Broker Publication: Connects to RABBITMQ_HOST (via os.getenv), publishes the event to the durable ecommerce_events fanout exchange with delivery_mode=2 (persistent message), and immediately returns the PENDING order so the edge API can respond with HTTP 202 Accepted.
### def update_order_saga_status(order_id: UUID, new_status: str, reason: str | None = None) -> bool
* Uses with transaction.atomic(): and Order.objects.select_for_update() to safely update the terminal status of an asynchronous order when final Saga events arrive.
---
## 4. Synchronous Entry Point — Edge REST API (orders/api/)
### orders/api/schemas.py
* class CheckoutRequest(Schema): Pydantic input contract validating sku: str, quantity: int = 1, amount: Decimal, and optional chaos flags (simulate_delay_ms: int = 0, force_decline: bool = False).
* class CheckoutResponse(Schema): Pydantic output contract returning order_id: UUID, status: str, and message: str.
### orders/api/rest_api.py
* @api.post("/sincrono", response={200, 400, 402, 504}):
* def synchronous_checkout_endpoint(...): Invokes execute_synchronous_checkout and maps terminal order states to HTTP status codes: 200 (COMPLETED), 400 (FAILED_STOCK), 402 (FAILED_PAYMENT), or 504 Gateway Timeout (TIMEOUT_ORPHAN).
* @api.post("/assincrono", response={202: CheckoutResponse}):
* def asynchronous_checkout_endpoint(...): Invokes initiate_asynchronous_checkout and immediately returns HTTP 202 Accepted with status="PENDING".
---
## 5. Asynchronous Entry Point — Saga State Tracker (orders/management/commands/run_eda_worker.py)
### def process_checkout_saga_event(payload: dict, redis_client) -> str
Decoupled event processor tracking the choreography outcome:
* Atomic Idempotency Filter (is_new_event = redis_client.set(event_id, "processing", nx=True, ex=600)): Prevents duplicate state transitions via atomic SET NX EX locking in Redis.
* Event State Mapping:
* PagamentoAprovado: Transitions order to Order.STATUS_COMPLETED ("ORDER_COMPLETED").
* FalhaReservaEstoque: Transitions order to Order.STATUS_FAILED_STOCK with failure reason ("ORDER_FAILED_STOCK").
* CompensarEstoque: Transitions order to Order.STATUS_FAILED_PAYMENT confirming financial rejection and stock compensation ("ORDER_FAILED_PAYMENT").
* Critical Failure Recovery: Deletes the Redis lock (redis_client.delete(event_id)) upon unexpected exceptions so the broker can safely requeue the message.
### class Command(BaseCommand)
* CLI entry point (python manage.py run_eda_worker). Reads RABBITMQ_HOST and REDIS_HOST from environment variables, binds durable queue checkout_saga_queue to the ecommerce_events fanout exchange with prefetch_count=1, and manages manual basic_ack / basic_nack.
---
## 6. Automated Test Suite (orders/tests/)
To execute all 14 automated tests (requires postgres-checkout container running), run python manage.py test:
### orders/tests/test_rest_api.py (class GatewayCheckoutRestTests)
* test_sync_checkout_happy_path: Mocks 200 responses across Storage, Payment, and Notification (mock_post.call_count == 3); asserts HTTP 200 and COMPLETED order status.
* test_sync_checkout_completes_even_if_notification_fails: Mocks 200 on Storage and Payment followed by requests.ConnectionError on Notification; asserts the order still completes (HTTP 200, COMPLETED).
* test_sync_checkout_fails_on_storage_business_error: Mocks 400 from Storage; asserts HTTP 400, FAILED_STOCK status, and verifies Payment is never called.
* test_sync_checkout_fails_on_storage_network_exception: Simulates requests.ConnectionError on Storage; asserts HTTP 400 and FAILED_STOCK.
* test_sync_checkout_payment_declined_leaves_orphan_stock: Mocks 200 on Storage followed by 402 on Payment; asserts HTTP 402 and FAILED_PAYMENT.
* test_sync_checkout_payment_timeout_chaos_scenario_a: Simulates requests.Timeout on Payment after Storage approval; asserts HTTP 504, TIMEOUT_ORPHAN status, and confirms timeout=2.0 was enforced.
* test_sync_checkout_payment_crash_chaos_scenario_b: Simulates requests.ConnectionError on Payment (emulating docker stop); asserts HTTP 504 and TIMEOUT_ORPHAN.
* test_async_checkout_returns_202_and_publishes_event: Mocks RabbitMQ connection; asserts immediate HTTP 202, PENDING database persistence, and PedidoCriado publication with delivery_mode=2.
### orders/tests/test_eda_worker.py (class GatewayCheckoutEdaTests)
* test_saga_pagamento_aprovado_completes_order: Processes PagamentoAprovado and asserts order transitions from PENDING to COMPLETED.
* test_saga_falha_reserva_estoque_updates_order: Processes FalhaReservaEstoque and asserts order transitions to FAILED_STOCK with recorded reason.
* test_saga_compensar_estoque_updates_order_to_failed_payment: Processes CompensarEstoque and asserts order transitions to FAILED_PAYMENT.
* test_saga_idempotency_ignores_duplicate_event: Configures mock_redis.set.return_value = False; asserts "DUPLICATE_IGNORED" and preserves PENDING state.
* test_saga_order_not_found_returns_safely: Sends event for a non-existent UUID; asserts "ORDER_NOT_FOUND" without crashing.
* test_saga_critical_error_deletes_redis_lock: Sends malformed order_id raising ValueError; asserts redis_client.delete(event_id) is called before exception propagation.
---
## 7. Containerization & Environment Variables
* Configured via os.getenv in config/settings.py, orders/services.py, and run_eda_worker.py (DB_HOST, DB_PORT, RABBITMQ_HOST, REDIS_HOST, STORAGE_REST_URL, PAYMENT_REST_URL, NOTIFICATION_REST_URL) to operate across net_checkout and net_eventos Docker networks.