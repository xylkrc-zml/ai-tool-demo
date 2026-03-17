import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


def is_token_valid(token: Optional[str]) -> bool:
    """格式 xxx.时间戳，5 分钟内有效。"""
    if not token or not isinstance(token, str):
        return False

    parts = token.split(".", 1)
    if len(parts) != 2:
        return False

    try:
        issued_at = datetime.fromisoformat(parts[1])
    except ValueError:
        return False

    if issued_at < datetime.utcnow() - timedelta(minutes=5):
        return False

    return True


app = FastAPI(title="AI Gateway with Age Verification")


@app.middleware("http")
async def age_verification_middleware(request: Request, call_next):
    """无有效 token 则 403。"""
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


@app.post("/ai/chat")
async def ai_chat_proxy():
    """验证通过后的占位入口。"""
    return {"message": "request passed age verification and may call AI engine"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8002)

