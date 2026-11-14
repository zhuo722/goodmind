"use client";

import { useCallback, useRef, useState } from "react";
import { apiFetch } from "@/lib/api";
import { consumeSse } from "@/lib/sse";

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  failed?: boolean;
}

export type ChatPhase = "idle" | "streaming" | "error";

export interface ChatState {
  messages: ChatMessage[];
  phase: ChatPhase;
  send: (content: string) => Promise<boolean>;
  reset: () => void;
}

export function useChat(): ChatState {
  const nextId = useRef(1);
  const sessionId = useRef<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [phase, setPhase] = useState<ChatPhase>("idle");

  const patch = useCallback((id: number, update: (message: ChatMessage) => ChatMessage) => {
    setMessages((current) => current.map((item) => (item.id === id ? update(item) : item)));
  }, []);

  const send = useCallback(async (raw: string) => {
    const content = raw.trim();
    if (!content || phase === "streaming") return false;
    const userId = nextId.current++;
    const assistantId = nextId.current++;
    setPhase("streaming");
    setMessages((current) => [
      ...current,
      { id: userId, role: "user", content },
      { id: assistantId, role: "assistant", content: "" },
    ]);

    let failed = false;
    try {
      const response = await apiFetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId: sessionId.current, message: content }),
      });
      await consumeSse(response, (event) => {
        if (event.type === "meta") sessionId.current = event.sessionId;
        if (event.type === "token") {
          patch(assistantId, (item) => ({ ...item, content: item.content + (event.content || "") }));
        }
        if (event.type === "error") {
          failed = true;
          patch(assistantId, (item) => ({
            ...item,
            failed: true,
            content: item.content || event.message || "这次回应没有成功生成，可以再说一次吗？",
          }));
        }
      });
    } catch (error) {
      failed = true;
      const detail = error instanceof Error ? error.message : "未知错误";
      patch(assistantId, (item) => ({ ...item, failed: true, content: `消息没有发出去：${detail}` }));
    }
    setPhase(failed ? "error" : "idle");
    return !failed;
  }, [patch, phase]);

  const reset = useCallback(() => {
    sessionId.current = null;
    setMessages([]);
    setPhase("idle");
  }, []);

  return { messages, phase, send, reset };
}
