"""Bound telemetry bodies before FastAPI parses JSON."""
from starlette.responses import JSONResponse

BATCH_LIMIT = 1024 * 1024
SMALL_LIMIT = 16 * 1024
LIMITS = {
    "/discord/activity/batch": BATCH_LIMIT,
    "/events": SMALL_LIMIT,
    "/discord/heartbeat": SMALL_LIMIT,
}


class TelemetryBodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)

        path = scope["path"]
        root = scope.get("root_path", "")
        if root and path.startswith(root.rstrip("/") + "/") and path not in LIMITS:
            path = path[len(root.rstrip("/")):]
        limit = LIMITS.get(path.rstrip("/"), BATCH_LIMIT)

        async def reject(code):
            detail = "Request body too large." if code == 413 else "Invalid body length."
            await JSONResponse({"detail": detail}, status_code=code)(scope, receive, send)

        lengths = [v.strip() for k, v in scope["headers"] if k.lower() == b"content-length"]
        declared = None
        if lengths:
            if len(lengths) != 1 or not lengths[0].isdigit():
                return await reject(400)
            digits = lengths[0].lstrip(b"0") or b"0"
            if len(digits) > len(str(limit)) or int(digits) > limit:
                return await reject(413)
            declared = int(digits)

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > limit:
                return await reject(413)
            body.extend(chunk)
            if not message.get("more_body", False):
                break
        if declared is not None and len(body) != declared:
            return await reject(400)

        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
