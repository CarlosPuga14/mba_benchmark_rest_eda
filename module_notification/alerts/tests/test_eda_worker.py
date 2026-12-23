import uuid

from unittest.mock import MagicMock
from django.test import TestCase
from alerts.management.commands.run_eda_worker import process_notification_event
from alerts.models import NotificationLog


class NotificationEdaWorkerTests(TestCase):
    def setUp(self):
        self.mock_redis = MagicMock()
        self.mock_redis.set.return_value = True


    def test_eda_payment_approved_sends_success_notification(self):
        """
        It must record ORDER_CONFIRMED notification when PaymentApproved is received
        """
        order_id = str(uuid.uuid4())
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "PaymentApproved",
            "data": {"order_id": order_id}
        }

        response = process_notification_event(payload, self.mock_redis)

        self.assertEqual(response, "SUCCESS_NOTIFICATION_SENT")
        self.assertTrue(NotificationLog.objects.filter(
                                                        order_id = uuid.UUID(order_id),
                                                        notification_type = NotificationLog.TYPE_SUCCESS,
                                                        channel_mode = NotificationLog.CHANNEL_EDA).exists())


    def test_eda_fail_reserve_stock_sends_failure_notification(self):
        """
        It must record ORDER_FAILED notification when FailureReserveStock is received
        """
        order_id = str(uuid.uuid4())
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "FailureReserveStock",
            "data": {"order_id": order_id, "reason": "Sem estoque"}
        }

        response = process_notification_event(payload, self.mock_redis)

        self.assertEqual(response, "FAILURE_NOTIFICATION_SENT")
        self.assertTrue(NotificationLog.objects.filter(
                                                        order_id = uuid.UUID(order_id),
                                                        notification_type = NotificationLog.TYPE_FAILURE).exists())


    def test_eda_compensate_stock_sends_failure_notification(self):
        """
        It must record ORDER_FAILURE notification when CompensateStock is received
        """
        order_id = str(uuid.uuid4())
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "CompensateStock",
            "data": {"order_id": order_id, "reason": "Card Refused"}
        }

        response = process_notification_event(payload, self.mock_redis)

        self.assertEqual(response, "FAILURE_NOTIFICATION_SENT")

        log = NotificationLog.objects.get(order_id = uuid.UUID(order_id))
        self.assertIn("Card Refused", log.message)


    def test_eda_ignores_intermediate_events(self):
        """
        It must ignore intermediate events with OrderCreated or ReservedStock
        """
        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "OrderCreated",
            "data": {"order_id": str(uuid.uuid4())}
        }

        response = process_notification_event(payload, self.mock_redis)

        self.assertEqual(response, "IGNORED_EVENT")
        self.assertEqual(NotificationLog.objects.count(), 0)


    def test_eda_idempotency_blocks_duplicate_event(self):
        """
        It must ignore event through atomic blocking SET NX in Redis
        """
        self.mock_redis.set.return_value = False

        payload = {
            "event_id": str(uuid.uuid4()),
            "event_type": "PaymentApproved",
            "data": {"order_id": str(uuid.uuid4())}
        }

        response = process_notification_event(payload, self.mock_redis)

        self.assertEqual(response, "DUPLICATE_IGNORED")
        self.assertEqual(NotificationLog.objects.count(), 0)


    def test_eda_critical_error_deletes_redis_lock(self):
        """
        It must delete key in Redis in case of critical error to allow requeue
        """
        event_id = str(uuid.uuid4())
        payload = {
            "event_id": event_id,
            "event_type": "PaymentApproved",
            "data": {"order_id": "uuid_invalid"}
        }

        with self.assertRaises(ValueError):
            process_notification_event(payload, self.mock_redis)

        self.mock_redis.delete.assert_called_once_with(event_id)
