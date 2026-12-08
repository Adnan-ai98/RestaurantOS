from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:
    """The desktop UI (Vite dev server, Electron file://, or the nginx container) calls the API from a different origin.
    Authentication uses an Authorization header, not cookies, so allowing any origin does not expose sessions.
    Set CORS_ALLOWED_ORIGINS (comma separated) to restrict it."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.allowed = [o.strip() for o in getattr(settings, "CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]

    def __call__(self, request):
        if request.method == "OPTIONS" and "HTTP_ACCESS_CONTROL_REQUEST_METHOD" in request.META:
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        origin = request.META.get("HTTP_ORIGIN", "")
        if not self.allowed:
            response["Access-Control-Allow-Origin"] = "*"
        elif origin in self.allowed or origin == "null":
            response["Access-Control-Allow-Origin"] = origin
            response["Vary"] = "Origin"
        response["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-Device-Secret"
        response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        response["Access-Control-Max-Age"] = "600"
        return response
