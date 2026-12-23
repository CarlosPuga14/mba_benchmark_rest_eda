# Latency vs. Resilience: Performance and Consistency Benchmark Between REST and EDA
Comparative experimental benchmark evaluating synchronous request-response (REST) and asynchronous Event-Driven Architecture (EDA) paradigms in distributed microservices (MBA in Software Engineering — USP/Esalq).
---
## 1. Academic Scope & Research Methodology
* Research Objective: Objectively map architectural trade-offs between tail latency (p95/p99), logical data consistency, infrastructure resource consumption (CPU/RAM), failure recovery (MTTR), and structural code complexity under controlled Chaos Engineering scenarios.
* Architectural Neutrality: Strictly unbiased experimental setup comparing identical e-commerce checkout workflows (Checkout -> Storage -> Payment -> Notification) implemented side-by-side in REST and EDA.
* Core Architectural Patterns: Database-per-Service (isolated PostgreSQL instances across Docker virtual networks), Orchestrated/Choreographed Saga Pattern with compensating transactions, and atomic Redis idempotency locks (SET NX EX).
---
## 2. Technology Stack & Infrastructure
* Application Layer: Python 3.14, Django 5.1.2, Django Ninja 1.3.0 (Pydantic v2), Pika (AMQP), Requests, and Psycopg 3.
* Messaging & Caching: RabbitMQ 3 (Management Alpine — Fanout Exchange ecommerce_events, durable queues, delivery_mode=2) and Redis 7 (Alpine — atomic idempotency cache with 600s TTL).
* Persistence Layer: Three isolated PostgreSQL 16 instances (postgres-checkout on 5432, postgres-storage on 5433, postgres-db_payment on 5434) and SQLite for notification logs.
* Containerization & Orchestration: Docker & Docker Compose managing 13 containers across 4 isolated bridge networks (net_checkout, net_storage, net_payment, net_eventos).
* Benchmarking & Static Analysis: Locust (load generation) and Radon (Lines of Code and McCabe Cyclomatic Complexity).
---
## 3. Repository Structure
* gateway_checkout/: Edge orchestrator microservice (Port 8000). Exposes synchronous (/api/checkout/sincrono with strict timeout=2.0s) and asynchronous (/api/checkout/assincrono returning HTTP 202 Accepted) endpoints, plus Saga state tracking worker.
* module_storage/: Inventory microservice (Port 8001). Implements pessimistic row-level locking (select_for_update) to prevent overselling and executes compensating rollbacks (CompensarEstoque).
* module_payment/: Financial billing microservice (Port 8002). Supports controlled latency injection (simulate_delay_ms) and forced declines (force_decline) to trigger Saga rollbacks.
* module_notification/: Customer alert microservice (Port 8003). Closes the checkout pipeline via REST and EDA consumers with composite unique constraints.
* infra/: Contains docker-compose.yml defining all 13 containers, healthchecks, and isolated network boundaries.
* load_tests/: Experimental harness containing database reset/seed scripts (setup_experiment.py), Locust traffic profiles (locustfile.py), and automated metrics collection (collect_metrics.py).
---
## 4. Chaos Engineering Scenarios & Evaluated Metrics
### Chaos Scenarios
* Scenario A (Cascading Latency): Injects 2500ms latency into Payment, breaching the 2.0s REST timeout and leaving orphaned stock (TIMEOUT_ORPHAN).
* Scenario B (Abrupt Service Crash): Terminates service-payment-rest (docker stop service-payment-rest) mid-flight after inventory reservation to measure state divergence.
* Scenario C (Strict Unit Concurrency): Concurrent requests targeting a single-unit SKU (available_quantity = 1) to test race conditions and pessimistic locking.
* Scenario D (Unthrottled Traffic Bursts): High-concurrency spikes without backpressure to measure queue buildup and consumer CPU/RAM saturation in EDA.
### Quantitative Metrics
* Metric 1: Tail Latency percentiles (p95 and p99) via Locust.
* Metric 2: Residual Logical Inconsistency Rate (orphaned reservations vs. completed/compensated orders across PostgreSQL databases).
* Metric 3: Container CPU and Memory footprint via docker stats.
* Metric 4: Mean Time to Recovery (MTTR) and queue drain duration in RabbitMQ.
* Metric 5: Structural Code Complexity (LOC and McCabe Cyclomatic Complexity via Radon).
---
## 5. Quick Start & Operational Commands
### Local Environment Setup
Activate the virtual environment from the repository root:
* source .venv/bin/activate
* Export dependencies (if updated): pip freeze > requirements.txt
### Docker Cluster Management (13 Containers)
Navigate to the infra/ directory (cd infra):
* Build images and start all 13 containers: docker compose up -d --build
* Start existing containers without rebuilding: docker compose up -d
* Check status of all containers: docker compose ps
* View real-time logs of a specific service: docker compose logs -f gateway-checkout-rest
* Monitor real-time CPU and RAM consumption (Metric 3): docker stats
* Stop and remove containers (preserving database volumes): docker compose down
* Stop and wipe all database volumes (full reset): docker compose down -v
* Force cleanup of orphaned containers/networks (if needed): docker stop \$(docker ps -aq) && docker rm $(docker ps -aq) && docker network prune -f
### Chaos Injection & Database Inspection Commands
* Simulate Scenario B (Crash Payment REST service): docker stop service-payment-rest
* Recover Payment REST service: docker start service-payment-rest
* Inspect Checkout DB tables: docker exec -it postgres-checkout psql -U user_checkout -d db_checkout -c "\dt"
* Inspect Storage DB tables: docker exec -it postgres-storage psql -U user_storage -d db_storage -c "\dt"
* Inspect Payment DB tables: docker exec -it postgres-db_payment psql -U user_payment -d db_payment -c "\dt"
* RabbitMQ Management UI: http://localhost:15672 (credentials: guest / guest)
* Swagger / OpenAPI Interactive Docs: http://localhost:8000/api/checkout/docs (Checkout), http://localhost:8001/api/storage/docs (Storage), http://localhost:8002/api/payment/docs (Payment), http://localhost:8003/api/notification/docs (Notification)
### Running Automated Unit Test Suites (41 Total Tests)
Requires PostgreSQL containers running for Checkout, Storage, and Payment:
* module_storage (8 tests): cd module_storage && python manage.py test
* module_payment (9 tests): cd module_payment && python manage.py test
* gateway_checkout (14 tests): cd gateway_checkout && python manage.py test
* module_notification (10 tests): cd module_notification && python manage.py test
### Running Load & Chaos Experiments
Navigate to load_tests/ (cd load_tests) with the full Docker cluster active:
* 1. Reset databases and seed catalog (NOTEBOOK-01 & LIMITED-01): python setup_experiment.py
* 2. Start Locust Web UI (http://localhost:8089): locust -f locustfile.py --host=http://127.0.0.1:8000
* 3. Run specific user profile (e.g., REST Baseline): locust -f locustfile.py --host=http://127.0.0.1:8000 RestBaselineUser
* 4. Collect logical consistency and Radon complexity metrics: python collect_metrics.py
