import asyncio
import logging
import os
from typing import Dict, List, Optional

import httpx
from fastapi import FastAPI, Header, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

app = FastAPI(title="AI Chat BFF")


class ChatRequest(BaseModel):
    """前端请求体：会话 ID + 用户问题。"""

    session_id: str
    user_message: str


class ChatDelta(BaseModel):
    """返回给前端的一条流式消息。"""

    session_id: str
    delta: str
    finished: bool = False


# 用内存简单记录每个 session 的对话历史
SESSION_STORE: Dict[str, List[dict]] = {}


async def call_deepseek_stream(session_id: str, user_message: str, history: List[dict]):
    """调用 DeepSeek 流式接口，逐小段产出文本。"""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        logging.error("DEEPSEEK_API_KEY 未配置，无法调用 DeepSeek 接口")
        # 简单兜底文案，避免前端没任何输出
        return "后端未正确配置 DeepSeek API Key，请联系管理员。"

    # 把历史对话转换成 DeepSeek 兼容的 messages 格式
    messages = []
    for item in history:
        role = item.get("role")  # "user" / "assistant"
        content = item.get("content", "")
        if role in ("user", "assistant"):
            messages.append({"role": role, "content": content})

    # 当前这条用户消息也补进去，保证和历史一起发给 DeepSeek
    messages.append({"role": "user", "content": user_message})

    url = "https://api.deepseek.com/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "deepseek-chat",
        "messages": messages,
        "stream": True,  # 启用 DeepSeek 自身的流式输出
    }

    # 用 client.stream + aiter_lines 逐行读取 DeepSeek SSE
    async with httpx.AsyncClient(timeout=None) as client:
        try:
            async with client.stream(
                "POST", url, headers=headers, json=payload
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    line = line.strip()
                    # DeepSeek/OpenAI 风格：只关心以 "data: " 开头的行
                    if not line.startswith("data: "):
                        continue
                    raw = line[len("data: ") :].strip()
                    if raw == "[DONE]":
                        break
                    try:
                        obj = httpx.Response(200, text=raw).json()
                    except Exception:
                        logging.warning("解析 DeepSeek SSE 行失败: %s", raw)
                        continue
                    try:
                        delta_text = (
                            obj["choices"][0]["delta"].get("content") or ""
                        )
                    except (KeyError, IndexError, TypeError):
                        continue
                    if delta_text:
                        # 把这一小段新增内容交给调用方
                        yield delta_text
        except httpx.HTTPError as e:
            logging.error("调用 DeepSeek 流式接口失败: %s", e)
            # 出错时吐一条错误提示，避免前端完全没响应
            yield "调用 DeepSeek 接口失败，请稍后重试。"


async def fake_llm_stream(session_id: str, user_message: str, request: Request):
    """一边从 DeepSeek 读流，一边转成 SSE 推给前端。"""

    # 记录本轮用户问题
    history = SESSION_STORE.setdefault(session_id, [])
    history.append({"role": "user", "content": user_message})

    # 先发一个「开始了但还没内容」的事件，触发前端 loading
    first_event = ChatDelta(session_id=session_id, delta="", finished=False)
    yield f"data: {first_event.model_dump_json(ensure_ascii=False)}\n\n"

    # 从 DeepSeek 逐小段读取文本，并立刻转发给前端
    full_answer_parts: List[str] = []
    async for delta_text in call_deepseek_stream(session_id, user_message, history):
        # 前端连接断开时直接停止
        if await request.is_disconnected():
            logging.info("客户端中断，停止生成，session_id=%s", session_id)
            return
        full_answer_parts.append(delta_text)
        delta = ChatDelta(session_id=session_id, delta=delta_text, finished=False)
        # 把这一小段文本按 ChatDelta 格式发给前端
        yield f"data: {delta.model_dump_json(ensure_ascii=False)}\n\n"
        # 轻微延迟，可按需删掉
        await asyncio.sleep(0.005)

    # 把完整回答拼起来，加入历史，方便多轮对话
    full_answer = "".join(full_answer_parts)
    history.append({"role": "assistant", "content": full_answer})

    # 最后发一个 finished=True，告诉前端已经结束
    final_event = ChatDelta(session_id=session_id, delta="", finished=True)
    yield f"data: {final_event.model_dump_json(ensure_ascii=False)}\n\n"


@app.post("/bff/chat_stream")
async def chat_stream(
    chat: ChatRequest,
    request: Request,
    x_session_id: Optional[str] = Header(default=None, alias="X-Session-ID"),
):
    """校验 session_id，并把 DeepSeek 流按 SSE 转发给前端。"""

    # 头和 body 都有 session_id，这里做简单一致性校验
    session_id = x_session_id or chat.session_id
    if not session_id or session_id != chat.session_id:
        return StreamingResponse(
            content=iter(
                [
                    "data: "
                    + ChatDelta(
                        session_id=chat.session_id,
                        delta="invalid session",
                        finished=True,
                    ).model_dump_json(ensure_ascii=False)
                    + "\n\n"
                ]
            ),
            media_type="text/event-stream",
        )

    async def event_generator():
        # 继续往外转发 fake_llm_stream 生成的 SSE 文本
        async for chunk in fake_llm_stream(session_id, chat.user_message, request):
            yield chunk

    return StreamingResponse(event_generator(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)