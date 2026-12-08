from django.urls import re_path
from .consumers import KitchenConsumer

websocket_urlpatterns = [re_path(r"^ws/kitchen/(?P<branch_id>[0-9a-f-]+)/$", KitchenConsumer.as_asgi())]
