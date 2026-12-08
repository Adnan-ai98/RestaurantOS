from django.db import connection
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        return Response({"status": "ok", "database": "ok"})
    except Exception as exc:  # pragma: no cover
        return Response({"status": "degraded", "database": str(exc)}, status=503)
