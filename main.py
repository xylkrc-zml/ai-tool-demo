import json
import logging
import time
from datetime import datetime
from typing import Optional

import requests
from fastapi import FastAPI
from pydantic import BaseModel, EmailStr


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

app = FastAPI(title="AI Tool Calling Demo")


class B2BLeadPayload(BaseModel):
    email: EmailStr
    estimated_volume: int


class ToolResult(BaseModel):
    success: bool
    message: str
    detail: Optional[dict] = None


N8N_WEBHOOK_URL = "https://example.com/webhook/create_b2b_lead"
MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 1.0
DEAD_LETTER_FILE = "dead_letter_b2b_leads.log"


def send_to_dead_letter_queue(payload: dict, error: str) -> None:
    record = {
        "timestamp": datetime.utcnow().isoformat(),
        "payload": payload,
        "error": error,
    }
    try:
        with open(DEAD_LETTER_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as e:
        logging.error("写入死信队列失败: %s", e)


def call_n8n_webhook(payload: dict) -> None:
    # 真实环境下去掉模拟逻辑，直接保留 requests 调用
    resp = requests.post(N8N_WEBHOOK_URL, json=payload, timeout=5)
    if resp.status_code == 504:
        raise requests.HTTPError("n8n 返回 504", response=resp)
    if not resp.ok:
        raise requests.HTTPError(f"n8n 返回非 2xx: {resp.status_code}", response=resp)


def call_create_b2b_lead_with_retry(payload: dict) -> None:
    attempt = 0
    while attempt < MAX_RETRIES:
        try:
            call_n8n_webhook(payload)
            logging.info("n8n 调用成功: %s", payload)
            return
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
            attempt += 1
            logging.warning("n8n 调用失败，第 %d 次: %s", attempt, str(e))
            if attempt >= MAX_RETRIES:
                raise
            backoff = BASE_BACKOFF_SECONDS * (2 ** (attempt - 1))
            time.sleep(backoff)


@app.post("/tool/create_b2b_lead", response_model=ToolResult)
def create_b2b_lead_endpoint(body: B2BLeadPayload):
    payload = {
        "email": body.email,
        "estimated_volume": body.estimated_volume,
    }

    try:
        call_create_b2b_lead_with_retry(payload)
        return ToolResult(
            success=True,
            message="已成功为该大型分销商创建专属大客户线索，后续将有专人与其联系。",
            detail={"status": "pushed_to_n8n", "payload": payload},
        )
    except Exception as e:
        logging.error("create_b2b_lead 调用最终失败，将写入死信队列: %s", e)
        send_to_dead_letter_queue(payload, str(e))

        fallback_message = (
            "抱歉，我们的专属大客户通道当前排队人数较多，"
            "您的需求和预估进货量已被系统安全记录，"
            "稍后我们会优先为您处理，请您耐心等待。"
        )
        return ToolResult(
            success=False,
            message=fallback_message,
            detail={"status": "dead_letter", "payload": payload},
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
