from decimal import Decimal
from uuid import UUID
from ninja import Schema


class CheckoutRequest(Schema):
    sku:str
    quantity:int = 1
    amount:Decimal
    simulate_delay_ms:int = 0
    force_decline:bool = False


class CheckoutResponse(Schema):
    order_id:UUID
    status:str
    message:str