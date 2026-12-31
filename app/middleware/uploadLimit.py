from starlette.exceptions import HTTPException

from app import config


class LimitUpload:
    """Counts bytes while they arrive, so a huge upload is stopped early (CN_Design.md)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        total = 0
        limit = config.MAX_ZIP_BYTES + 64 * 1024  # room for the text fields

        async def counted_receive():
            nonlocal total
            message = await receive()
            total += len(message.get("body", b""))
            if total > limit:
                raise HTTPException(413, "upload too large")
            return message

        await self.app(scope, counted_receive, send)
