import json
import uuid

from django.test import Client, TestCase
from alerts.models import NotificationLog

class NotificationRestApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.url = "/api/notification/send"


    def test_send_success_notification_rest(self):
        """
        It must record success notification through REST and return HTTP 200
        """
        order_uuid = uuid.uuid4()
        payload = {
            "order_id": str(order_uuid),
            "notification_type": NotificationLog.TYPE_SUCCESS,
            "message": "Order Confirmed" 
        }

        response = self.client.post(self.url, data=json.dumps(payload), content_type="application/json")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["created"])
        self.assertEqual(NotificationLog.objects.count(), 1)


    def test_send_failure_notification_rest(self):
        """
        It must record failure notification through REST and return 200
        """
        order_uuid = uuid.uuid4()
        payload = {
            "order_id": str(order_uuid),
            "notification_type": NotificationLog.TYPE_FAILURE,
            "message": "Order Canceled"
        }

        response = self.client.post(self.url, data=json.dumps(payload), content_type="application/json")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(NotificationLog.objects.filter(
                                                        order_id=order_uuid, 
                                                        notification_type=NotificationLog.TYPE_FAILURE, 
                                                        channel_mode=NotificationLog.CHANNEL_REST).exists())
        
        
    def test_send_notification_idempotency_same_order_and_type(self):
        """
        It must not duplicate notification if it receives the same order_id and type twice
        """
        order_uuid = uuid.uuid4()
        payload = {
            "order_id": str(order_uuid),
            "notification_type": NotificationLog.TYPE_SUCCESS,
            "message": "Order confirmed"
        }

        response1 = self.client.post(self.url, data=json.dumps(payload), content_type="application/json")
        response2 = self.client.post(self.url, data=json.dumps(payload), content_type="application/json")

        self.assertEqual(response1.status_code, 200)
        self.assertTrue(response1.json()["created"])
        
        self.assertEqual(response2.status_code, 200)
        self.assertFalse(response2.json()["created"])

        self.assertEqual(NotificationLog.objects.count(), 1)


    def test_send_notification_invalid_type_returns_400(self):
        """
        It must reject with HTTP 400 if notification_type is not known
        """
        payload = {
            "order_id": str(uuid.uuid4()),
            "notification_type": "INVALID_TYPE",
            "message": "Test"
        }

        response = self.client.post(self.url, data=json.dumps(payload), content_type="application/json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], "INVALID_TYPE")
        self.assertEqual(NotificationLog.objects.count(), 0)
