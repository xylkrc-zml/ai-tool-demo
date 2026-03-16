import asyncio
import logging
from typing import Dict, List, Optional

from fastapi import FastAPI, Header, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

app = FastAPI(title="AI Chat BFF")


class ChatRequest(BaseModel):
    session_id: str
    user_message: str


class ChatDelta(BaseModel):
    session_id: str
    delta: str
    finished: bool = False


SESSION_STORE: Dict[str, List[dict]] = {}


async def fake_llm_stream(session_id: str, user_message: str, request: Request):
    history = SESSION_STORE.setdefault(session_id, [])
    history.append({"role": "user", "content": user_message})

    first_event = ChatDelta(session_id=session_id, delta="", finished=False)
    yield f"data: {first_event.model_dump_json(ensure_ascii=False)}\n\n"

    # 这里模拟大模型逐 token 输出
    fake_answer = f"针对会话 {session_id} 的回复：" + user_message[::-1]
    for ch in fake_answer:
        if await request.is_disconnected():
            logging.info("客户端中断，停止生成，session_id=%s", session_id)
            return
        delta = ChatDelta(session_id=session_id, delta=ch, finished=False)
        yield f"data: {delta.model_dump_json(ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.03)

    history.append({"role": "assistant", "content": fake_answer})
    final_event = ChatDelta(session_id=session_id, delta="", finished=True)
    yield f"data: {final_event.model_dump_json(ensure_ascii=False)}\n\n"


@app.post("/bff/chat_stream")
async def chat_stream(
    chat: ChatRequest,
    request: Request,
    x_session_id: Optional[str] = Header(default=None, alias="X-Session-ID"),
):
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
        async for chunk in fake_llm_stream(session_id, chat.user_message, request):
            yield chunk

    return StreamingResponse(event_generator(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)

