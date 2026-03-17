<template>
  <div v-if="visible" class="ai-chat-widget">
    <header class="ai-chat-header">
      <span>AI 助手</span>
      <button type="button" @click="handleClose">×</button>
    </header>

    <main class="ai-chat-body">
      <div class="ai-chat-messages">
        <div class="ai-chat-message user" v-if="userText">
          <strong>你：</strong>{{ userText }}
        </div>
        <div class="ai-chat-message assistant" v-if="assistantText">
          <strong>AI：</strong>{{ assistantText }}
        </div>
      </div>

      <form class="ai-chat-input" @submit.prevent="handleSend">
        <textarea
          v-model="input"
          placeholder="输入你的问题..."
          rows="3"
        />
        <button type="submit" :disabled="loading">
          {{ loading ? "生成中..." : "发送" }}
        </button>
      </form>
    </main>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from "vue";

// 窗口显示/隐藏
const visible = ref(true);
// 当前输入框内容
const input = ref("");
// 最近一条用户消息
const userText = ref("");
// 最近一条 AI 回复
const assistantText = ref("");
// 是否正在等待 AI 回复
const loading = ref(false);

// 用浏览器 localStorage 记录一个固定的会话 ID
const SESSION_KEY = "ai_chat_session_id";
const sessionId = ref<string>("");

// 记录本次请求的 AbortController，方便中途取消
let currentAbortController: AbortController | null = null;

// 保证当前浏览器里有一个稳定的 session_id
function ensureSessionId() {
  const existing = window.localStorage.getItem(SESSION_KEY);
  if (existing) {
    sessionId.value = existing;
    return;
  }
  const id =
    (window.crypto && "randomUUID" in window.crypto
      ? (window.crypto as any).randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`);
  sessionId.value = id;
  window.localStorage.setItem(SESSION_KEY, id);
}

// 组件挂载时初始化 session_id
onMounted(() => {
  ensureSessionId();
});

// 组件卸载时，如果还有请求在跑，就中断它
onBeforeUnmount(() => {
  if (currentAbortController) {
    currentAbortController.abort();
  }
});

// 点击发送时：把问题发给后端，并接收流式回复
async function handleSend() {
  if (!input.value.trim() || loading.value) return;

  userText.value = input.value; // 显示用户这次输入
  assistantText.value = ""; // 清空上一条 AI 回复
  loading.value = true; // 按钮进入「生成中」状态

  currentAbortController = new AbortController();
  const controller = currentAbortController;

  try {
    const response = await fetch("/bff/chat_stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Session-ID": sessionId.value,
      },
      body: JSON.stringify({
        session_id: sessionId.value,
        user_message: input.value,
      }),
      signal: controller.signal,
    });

    if (!response.ok || !response.body) {
      throw new Error("网络错误");
    }

    // 用 ReadableStream + TextDecoder 按片读取后端 SSE 文本
    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const chunkText = decoder.decode(value, { stream: true });

      // 服务器端按 SSE 格式返回：多行 "data: {...}\n\n"
      const events = chunkText
        .split("\n\n")
        .map((line) => line.trim())
        .filter((line) => line.startsWith("data:"));

      for (const evt of events) {
        const jsonStr = evt.slice("data:".length).trim();
        try {
          const data = JSON.parse(jsonStr) as {
            session_id: string;
            delta: string;
            finished: boolean;
          };
          if (data.delta) {
            assistantText.value += data.delta;
          }
          if (data.finished) {
            loading.value = false;
          }
        } catch {
          // 忽略单条解析失败
        }
      }
    }
  } catch (err) {
    if ((err as any).name === "AbortError") {
      return;
    }
    loading.value = false;
  } finally {
    currentAbortController = null;
  }
}

function handleClose() {
  visible.value = false;
  if (currentAbortController) {
    currentAbortController.abort();
  }
}
</script>

<style scoped>
.ai-chat-widget {
  position: fixed;
  right: 24px;
  bottom: 24px;
  width: 360px;
  max-height: 520px;
  display: flex;
  flex-direction: column;
  border-radius: 12px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.16);
  background: #ffffff;
  overflow: hidden;
  font-family: system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif;
}

.ai-chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  background: linear-gradient(135deg, #2563eb, #7c3aed);
  color: #ffffff;
  font-size: 14px;
}

.ai-chat-header button {
  background: transparent;
  border: none;
  color: inherit;
  cursor: pointer;
  font-size: 16px;
}

.ai-chat-body {
  display: flex;
  flex-direction: column;
  padding: 10px;
  gap: 8px;
}

.ai-chat-messages {
  flex: 1;
  overflow-y: auto;
  font-size: 14px;
}

.ai-chat-message {
  margin-bottom: 6px;
  line-height: 1.5;
}

.ai-chat-message.user strong {
  color: #1e293b;
}

.ai-chat-message.assistant strong {
  color: #2563eb;
}

.ai-chat-input {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ai-chat-input textarea {
  resize: none;
  border-radius: 8px;
  border: 1px solid #e5e7eb;
  padding: 8px 10px;
  font-size: 14px;
  outline: none;
}

.ai-chat-input textarea:focus {
  border-color: #2563eb;
  box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.2);
}

.ai-chat-input button {
  align-self: flex-end;
  padding: 6px 14px;
  border-radius: 999px;
  border: none;
  background: #2563eb;
  color: #ffffff;
  font-size: 13px;
  cursor: pointer;
}

.ai-chat-input button[disabled] {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>

