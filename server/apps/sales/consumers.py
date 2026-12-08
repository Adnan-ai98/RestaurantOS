import json
from urllib.parse import parse_qs
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer


class KitchenConsumer(AsyncJsonWebsocketConsumer):
    """Authenticated via ?token=...; the branch must be accessible to the user's membership and the role must hold
    kitchen.view. Clients send {"type":"resume","since":<last_seq>} after reconnect and then re-fetch /kitchen-tickets/."""

    async def connect(self):
        token = parse_qs(self.scope["query_string"].decode()).get("token", [""])[0]
        self.branch_id = self.scope["url_route"]["kwargs"]["branch_id"]
        if not await self.authorized(token):
            await self.close(code=4401); return
        self.group = f"kitchen_{self.branch_id}"
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    @database_sync_to_async
    def authorized(self, token):
        from rest_framework.authtoken.models import Token
        from apps.identity.models import Membership
        t = Token.objects.filter(key=token).select_related("user").first()
        if not t:
            return False
        m = Membership.objects.filter(user=t.user, active=True).select_related("role").first()
        if not m or not m.has_perm("kitchen.view"):
            return False
        return m.all_branches and m.organization.branches.filter(pk=self.branch_id).exists() or m.branches.filter(pk=self.branch_id).exists()

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive_json(self, content, **kw):
        if content.get("type") == "ping":
            await self.send_json({"type": "pong"})

    async def kitchen_event(self, event):
        await self.send_json({k: v for k, v in event.items() if k != "type"} | {"type": event["event"]})
