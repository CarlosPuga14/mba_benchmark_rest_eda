import json 
from unittest.mock import MagicMock, patch
import requests
from django.test import Client, TestCase
from orders.models import Order


class GatewayCheckoutRestTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.sync_url = "/api/checkout/sincrono"
        self.async_url = "/api/checkout/assincrono"
        self.valid_payload = {
            "sku": "NOTEBOOK-01",
            "quantity": 1,
            "amount": "3500.00"
        }


    @patch("orders.services.requests.post")
    def test_sync_checkout_happy_path(self, mock_post):
        """
        Should complete the synchronous checkout (HTTP 200) when both Inventory and Payment approve.
        """
        resp_200 = MagicMock(status_code=200)
        mock_post.side_effect = [resp_200, resp_200, resp_200]

        response = self.client.post(self.sync_url, data=json.dumps(self.valid_payload), content_type="applicaiton/json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], Order.COMPLETED)
        self.assertEqual(mock_post.call_count, 3)


    @patch("orders.services.requests.post")
    def test_sync_checkout_fails_on_storage_business_error(self, mock_post):
        """
        Should return HTTP 400 and skip the Payment service call if Inventory rejects the request.
        """
        resp_400 = MagicMock(status_code=400)
        resp_400.json.return_value = {"message": "Insufficient Stock"}
        mock_post.return_value = resp_400

        response = self.client.post(self.sync_url, data=json.dumps(self.valid_payload), content_type="application/json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], Order.FAILED_STOCK)
        self.assertEqual(mock_post.call_count, 1)
    

    @patch("orders.services.requests.post")
    def test_sync_checkout_fails_on_storage_network_excpetion(self, mock_post):
        """
        Should return HTTP 400 if the Inventory service is unreachable.
        """
        mock_post.side_effect = requests.ConnectionError("Connection refused")

        response = self.client.post(self.sync_url, data=json.dumps(self.valid_payload), content_type="application/json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], Order.FAILED_STOCK)


    @patch("orders.services.requests.post")
    def test_sync_checkout_payment_declined_leaves_orphan_stock(self, mock_post):
        """
        Should return HTTP 402 when Payment declines after inventory reservation.
        """
        resp_storage_ok = MagicMock(status_code=200)
        resp_payment_402 = MagicMock(status_code=402)
        resp_payment_402.json.return_value = {"message": "Refused Payment"}
        mock_post.side_effect = [resp_storage_ok, resp_payment_402]

        response = self.client.post(self.sync_url, data=json.dumps(self.valid_payload), content_type="application/json")

        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.json()["status"], Order.FAILED_PAYMENT)


    @patch("orders.services.requests.post")
    def test_sync_checkout_payment_timeout_chaos_scenario(self, mock_post):
        """
        Scenario A: Payment timeout (>2.0s) should return HTTP 504 and set the status to TIMEOUT_ORPHAN.
        """
        resp_storage_ok = MagicMock(status_code=200)
        mock_post.side_effect = [resp_storage_ok, requests.Timeout("Read timed out after 2.0s")]

        response = self.client.post(self.sync_url, data=json.dumps(self.valid_payload), content_type="application/json")

        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["status"], Order.TIMEOUT_ORPHAN)

        # checks if timeout was passed to method
        _, kwargs = mock_post.call_args_list[1]
        self.assertEqual(kwargs["timeout"], 2.0)


    @patch("orders.services.requests.post")
    def test_sync_checkout_payment_crash_chaos_scenario(self, mock_post):
        """
        Scenario B: Abrupt Payment service shutdown (docker stop) should return HTTP 504 and set the status to TIMEOUT_ORPHAN.
        """
        resp_storage_ok = MagicMock(status_code=200)
        mock_post.side_effect = [resp_storage_ok, requests.ConnectionError("Remote end closed connection")]

        response = self.client.post(self.sync_url, data=json.dumps(self.valid_payload), content_type="application/json")

        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["status"], Order.TIMEOUT_ORPHAN)


    @patch("orders.services.pika.BlockingConnection")
    def test_async_checkout_returns_202_and_publishes_event(self, mock_pika):
        """
        Should immediately return HTTP 202, persist the order with PENDING status, and publish PedidoCriado.
        """
        mock_channel = MagicMock()
        mock_pika.return_value.channel.return_value = mock_channel

        response = self.client.post(self.async_url, data=json.dumps(self.valid_payload), content_type="application/json")

        self.assertEqual(response.status_code, 202)
        
        data = response.json()
        self.assertEqual(data["status"], Order.PENDING)

        order = Order.objects.get(id=data["order_id"])
        self.assertEqual(order.architecture_mode, Order.MODE_EDA)

        mock_channel.basic_publish.assert_called_once()

        published_body = json.loads(mock_channel.basic_publish.call_args.kwargs["body"])
        self.assertEqual(published_body["event_type"], "OrderCreated")


    @patch("orders.services.requests.post")
    def test_sync_checkout_completes_even_if_notification_fails(self, mock_post):
        """ 
        it must conclude the order even if notification service fails
        """
        resp200 = MagicMock(status_code = 200)
        mock_post.side_effect = [resp200, resp200, requests.ConnectionError("Notification service down")]

        response = self.client.post(self.sync_url, data=json.dumps(self.valid_payload), content_type="application/json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], Order.COMPLETED)
        self.assertEqual(mock_post.call_count, 3)