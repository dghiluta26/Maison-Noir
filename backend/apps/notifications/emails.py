"""The order emails: an HTML version in the MAISON NOIR style and the same content as text."""
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .models import Notification

Type = Notification.Type

TEXTS = {
    Type.CONFIRMATION: {
        "subject": "Your MAISON NOIR order {number} is confirmed",
        "label": "Order confirmed",
        "title": "Thank you for your order",
        "message": "Your payment was received and we are preparing your order with care.",
    },
    Type.SHIPPED: {
        "subject": "Your MAISON NOIR order {number} is on its way",
        "label": "Order shipped",
        "title": "Your order is on its way",
        "message": "Your order has left our atelier and is travelling to the address below.",
    },
    Type.DELIVERED: {
        "subject": "Your MAISON NOIR order {number} was delivered",
        "label": "Order delivered",
        "title": "Your order has arrived",
        "message": "Your order was delivered. We hope it becomes part of your evenings.",
    },
    Type.REFUNDED: {
        "subject": "Your MAISON NOIR order {number} was cancelled and refunded",
        "label": "Order refunded",
        "title": "Your refund is on its way",
        "message": "Your order was cancelled and {total} RON were refunded to your card. "
        "Your bank may need a few days to show the amount.",
    },
}


def build_email(order, notification_type):
    """`order` with its saved names, prices and address; nothing is calculated here."""
    texts = TEXTS[notification_type]
    context = {
        **texts,
        "message": texts["message"].format(total=order.total),
        "order": order,
        "items": list(order.items.all()),
        "order_url": f"{settings.FRONTEND_URL}/account/orders/{order.number}",
    }
    email = EmailMultiAlternatives(
        subject=texts["subject"].format(number=order.number),
        body=render_to_string("notifications/order.txt", context),
        to=[order.customer_email],
    )
    email.attach_alternative(render_to_string("notifications/order.html", context), "text/html")
    return email
