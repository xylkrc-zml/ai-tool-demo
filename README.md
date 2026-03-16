# AI Tool Calling Demo（create_b2b_lead）

## 启动步骤

```bash
cd ai_tool_demo
python -m venv venv
source venv/bin/activate  # Windows 使用 venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

## 接口说明

- `POST /tool/create_b2b_lead`
  - 请求体：
    - `email`: 分销商联系人邮箱
    - `estimated_volume`: 预估进货量（整数）
  - 行为：
    - 使用指数退避策略调用内部 n8n Webhook（最多 3 次）
    - 若最终失败，写入本地死信日志 `dead_letter_b2b_leads.log`
    - 始终返回 200，通过 `message` 字段携带给大模型的自然语言说明，避免对前端暴露 500/504

