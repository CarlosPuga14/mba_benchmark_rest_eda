from locust import HttpUser, between, task

class RestBaselineUser(HttpUser):
    """
    Baseline Rest: synchronous flow normal and without injected failures
    """
    wait_time = between(1.5, 3.0)

    @task
    def checkout_sync_normal(self):
        url = "/api/checkout/sincrono"
        payload = {
            "sku": "NOTEBOOK-01",
            "quantity": 1,
            "amount": "3500.00",
            "simulate_delay_ms": 0
        }

        self.client.post(url, json=payload, name="REST /sincrono (Baseline)")


class RestChaosScenarioAUser(HttpUser):
    """
    Scenario A user: Inject 2500 ms in Payment greater than 2.0s (timeout)
    """
    wait_time = between(1.5, 3.0)

    @task
    def checkout_sync_latency_chaos(self):
        url = "/api/checkout/sincrono"
        payload = {
            "sku": "NOTEBOOK-01",
            "quantity": 1,
            "amount": "3500.00",
            "simulate_delay_ms": 2500       
        }

        with self.client.post(url, json=payload, catch_response=True, name="REST /sincrono (Scenario A)") as response:
            # HTTP 504 is the expected behavior under cascade failure in REST
            if response.status_code == 504:
                response.success() 


class EdaBaselineUser(HttpUser):
    """
    Baseline EDA and Scenario D: asynchronous flow (HTTP 202 immediately accepted)
    """
    wait_time = between(1.5, 3.0)

    @task
    def checkout_async_normal(self):
        url = "/api/checkout/assincrono"
        payload = {
            "sku": "NOTEBOOK-01",
            "quantity": 1,
            "amount": "3500.00",
            "simulate_delay_ms": 0
        }

        self.client.post(url, json=payload, name="EDA /assincrono (Baseline)")


class EdaChaosScenarioAUser(HttpUser):
    """ 
    Scenario A (EDA)
    """
    wait_time = between(1.5, 3.0)

    @task
    def checkout_async_latency_chaos(self):
        url = "/api/checkout/assincrono"
        payload = {
            "sku": "NOTEBOOK-01",
            "quantity": 1,
            "amount": "3500.00",
            "simulate_delay_ms": 2500
        }

        self.client.post(url, json=payload, name="EDA /assincrono (Chaos A)")


class RestConcurrencyScenarioCUser(HttpUser):
    """"
    Scenario C (REST): simultaneously disputs for unique item 
    """
    wait_time = between(0.1, 0.5)

    @task
    def buy_single_unit_rest(self):
        url = "/api/checkout/sincrono"
        payload = {
            "sku": "LIMITED-01",
            "quantity": 1,
            "amount": "999.00"
        }

        with self.client.post(url, json=payload, catch_response=True, name="Chaos Scenario C (REST)") as response:
            if response.status_code in (200, 400):
                response.success()


class EdaConcurrencyScenarioCUser(HttpUser):
    """
    Scenario C (EDA)
    """
    wait_time = between(0.1, 0.5)

    @task
    def buy_single_unit_eda(self):
        url = "/api/checkout/assincrono"
        payload = {
            "sku": "LIMITED-01",
            "quantity": 1,
            "amount": "999.00"
        }
        self.client.post(url, json=payload, name="Chaos Scneario C (EDA)")