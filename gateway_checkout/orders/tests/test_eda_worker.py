import uuid 
from decimal import Decimal
from unittest.mock import MagicMock
from django.test import TestCase
from orders.management.commands.run_eda_worker import process_checkout_saga_event
from orders.models import Order


class GatewayCheckoutEdaTests(TestCase):
    def setUp(self):
        self.mock_redis = MagicMock()
        self.mock_redis.set.return_value = True
        self.order = Order.objects.create(
            sku="MONITOR-01",
            quantity=1,
            amount=Decimal("1200.00"),
            architecture_mode=Order.MODE_EDA,
            status=Order.PENDING
        )


    def test_saga_payment_approved_completes_order(self):
        """
        Should update the order status to COMPLETED upon receiving PagamentoAprovado.
        """
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "PaymentApproved",
            "data": {"order_id": str(self.order.id)}
        }

        response = process_checkout_saga_event(payload, self.mock_redis)

        self.assertEqual(response, "ORDER_COMPLETED")
        
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.COMPLETED)


    def test_saga_stock_reservation_failed_updates_order(self):
        """
        Should update the order status to FAILED_STOCK upon receiving FalhaReservaEstoque.
        """
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "StockReservationFailed",
            "data": {
                "order_id": str(self.order.id),
                "reason": "Insufficient funds"
            }
        }

        response = process_checkout_saga_event(payload, self.mock_redis)

        self.assertEqual(response, "ORDER_FAILED_STOCK")
        
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.FAILED_STOCK)
        self.assertEqual(self.order.failure_reason, "Insufficient funds")


    def test_saga_compensate_stock_updates_order_to_faield_payment(self):
        """
        Should update the order status to FAILED_PAYMENT upon receiving CompensarEstoque.
        """
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "CompensateStock",
            "data": {
                "order_id": str(self.order.id),
                "reason": "Refused"
            }
        }

        response = process_checkout_saga_event(payload, self.mock_redis)

        self.assertEqual(response, "ORDER_FAILED_PAYMENT")

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.FAILED_PAYMENT)


    def test_saga_idempotency_ignores_duplicate_event(self):
        """
        Should ignore duplicate events using an atomic Redis SET NX operation.
        """
        self.mock_redis.set.return_value = False
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "PaymentApproved",
            "data": {"order_id": str(self.order.id)}
        }

        response = process_checkout_saga_event(payload, self.mock_redis)

        self.assertEqual(response, "DUPLICATE_IGNORED")
        
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.PENDING)


    def test_saga_order_not_found_returns_safety(self):
        """
        Should return ORDER_NOT_FOUND if the order UUID does not exist in the database.
        """
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "PaymentApproved",
            "data": {"order_id": str(uuid.uuid4())}
        }

        response = process_checkout_saga_event(payload, self.mock_redis)
        
        self.assertEqual(response, "ORDER_NOT_FOUND")


    def test_saga_critical_error_deletes_redis_lock(self):
        """
        Should remove the Redis lock in case of an unexpected error to allow message requeuing.
        """
        event_id = str(uuid.uuid4())
        payload = {
            "event_id": event_id,
            "event_type": "PaymentApproved",
            "data": {"order_id": "INVALID_UUI"}
        }

        with self.assertRaises(ValueError):
            process_checkout_saga_event(payload, self.mock_redis)

        self.mock_redis.delete.assert_called_once_with(event_id)