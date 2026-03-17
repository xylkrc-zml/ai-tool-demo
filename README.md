# AI Tool Calling Demo（注：内容由AI生成）

## 启动步骤（通用）

```bash
cd ai_tool_demo
python -m venv venv
source venv/bin/activate  # Windows 使用 venv\Scripts\activate
pip install -r requirements.txt
```

## main.py：创建 B2B lead 接口测试

- `POST /tool/create_b2b_lead`
  - 请求体：
    - `email`: 分销商联系人邮箱
    - `estimated_volume`: 预估进货量（整数）
  - 启动：
    ```bash
    uvicorn main:app --reload  # 监听 8000 端口
    ```
  - 示例请求：
    ```bash
    curl -X POST "http://127.0.0.1:8000/tool/create_b2b_lead" \
      -H "Content-Type: application/json" \
      -d '{"email": "demo@example.com", "estimated_volume": 1000}'
    ```

## chat_bff.py：DeepSeek 流式聊天 BFF 测试

- 启动：
  ```bash
  python chat_bff.py  # 监听 8001 端口
  ```
- 环境变量：
  ```bash
  export DEEPSEEK_API_KEY="你的_deepseek_api_key"
  ```
- 简单本地测试（模拟前端请求）：
  ```bash
  curl -N -X POST "http://127.0.0.1:8001/bff/chat_stream" \
    -H "Content-Type: application/json" \
    -H "X-Session-ID: test-session" \
    -d '{"session_id": "test-session", "user_message": "你好，介绍一下你自己"}'
  ```
  可以看到按 `data: {...}` 形式返回的 SSE 流。

## ai_gateway_middleware.py：年龄验证网关测试

- 启动：
  ```bash
  python ai_gateway_middleware.py  # 监听 8002 端口
  ```
- 情况一：**不带 token 或 token 非法 → 403**
  ```bash
  curl -X POST http://127.0.0.1:8002/ai/chat
  ```
- 情况二：**带有效 token → 200**
  ```bash
  cd ai_tool_demo
  T=$(python -c "from datetime import datetime; print('ok.'+datetime.utcnow().isoformat())")
  curl -X POST http://127.0.0.1:8002/ai/chat -H "X-Age-Verified-Token: $T"
  ```
  预期返回：
  ```json
  {"message": "request passed age verification and may call AI engine"}
  ```

