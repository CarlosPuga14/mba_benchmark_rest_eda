from uuid import UUID
from ninja import Schema

class NotificationRequest(Schema):
    order_id:UUID
    notification_type:str
    message:str

class NotificationResponse(Schema):
    status:str
    created:bool
    message:str