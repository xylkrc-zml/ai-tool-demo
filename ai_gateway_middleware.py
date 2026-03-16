import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware import Middleware
from fastapi.responses import JSONResponse


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


def is_token_valid(token: Optional[str]) -> bool:
    if not token or not isinstance(token, str):
        return False

    parts = token.split(".")
    if len(parts) != 2:
        return False

    try:
        issued_at = datetime.fromisoformat(parts[1])
    except ValueError:
        return False

    if issued_at < datetime.utcnow() - timedelta(minutes=5):
        return False

    return True


async def age_verification_middleware(request: Request, call_next):
    token = request.headers.get("X-Age-Verified-Token")

    if not is_token_valid(token):
        client_host = request.client.host if request.client else None
        log_payload = {
            "event": "age_verification_block",
            "timestamp": datetime.utcnow().isoformat(),
            "path": request.url.path,
            "method": request.method,
            "client_ip": client_host,
            "user_agent": request.headers.get("User-Agent"),
            "reason": "invalid_or_expired_age_token",
            "token_present": bool(token),
        }
        logging.warning("Forbidden request: %s", log_payload)
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=log_payload,
        )

    response: Response = await call_next(request)
    return response


middleware = [Middleware(age_verification_middleware)]

app = FastAPI(title="AI Gateway with Age Verification", middleware=middleware)


@app.post("/ai/chat")
async def ai_chat_proxy():
    return {"message": "request passed age verification and may call AI engine"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8002)

