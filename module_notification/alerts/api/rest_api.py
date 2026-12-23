from django.http import HttpRequest
from ninja import NinjaAPI
from alerts.models import NotificationLog
from alerts.services import dispatch_notification
from .schemas import NotificationRequest, NotificationResponse

api = NinjaAPI(title="Notification Microservice - REST API")

@api.post("/send", response={200: NotificationResponse, 400: NotificationResponse})
def send_notification_endpoint(request:HttpRequest, payload:NotificationRequest):
    valid_types = {NotificationLog.TYPE_SUCCESS, NotificationLog.TYPE_FAILURE}

    if payload.notification_type not in valid_types:
        response = {
            "status": "INVALID_TYPE",
            "created": False,
            "message": f"Invalid type {payload.notification_type}. Use {valid_types} instead"
        }

        return 400, response

    _, created = dispatch_notification(payload.order_id, payload.notification_type, NotificationLog.CHANNEL_REST, payload.message)

    response = {
        "status": "SENT",
        "created": created,
        "message": "Notification processed successfully"
    }

    return 200, response