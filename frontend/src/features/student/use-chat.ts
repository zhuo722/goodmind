"use client";

import { useCallback, useRef, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { consumeSse } from "@/lib/sse";
import type { ChatStage } from "@/types/api";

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
  /** What the agents are doing before the first word arrives. */
  stage: ChatStage | null;
  send: (content: string) => Promise<boolean>;
  reset: () => void;
}

export function useChat(): ChatState {
  const t = useI18n();
  const nextId = useRef(1);
  const sessionId = useRef<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [phase, setPhase] = useState<ChatPhase>("idle");
  const [stage, setStage] = useState<ChatStage | null>(null);

  const patch = useCallback((id: number, update: (message: ChatMessage) => ChatMessage) => {
    setMessages((current) => current.map((item) => (item.id === id ? update(item) : item)));
  }, []);

  const send = useCallback(async (raw: string) => {
    const content = raw.trim();
    if (!content || phase === "streaming") return false;
    const userId = nextId.current++;
    const assistantId = nextId.current++;
    setPhase("streaming");
    setStage(null);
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
        // locale only matters when the message itself has no detectable language (e.g. just emoji).
        body: JSON.stringify({ sessionId: sessionId.current, message: content, locale: t.locale }),
      });
      await consumeSse(response, (event) => {
        if (event.type === "progress") setStage(event.stage);
        if (event.type === "meta") sessionId.current = event.sessionId;
        // The output guard swapped the reply for a safer one; replace what was streamed so far.
        if (event.type === "replace") patch(assistantId, (item) => ({ ...item, content: event.content }));
        if (event.type === "token") {
          patch(assistantId, (item) => ({ ...item, content: item.content + (event.content || "") }));
        }
        if (event.type === "error") {
          failed = true;
          patch(assistantId, (item) => ({
            ...item,
            failed: true,
            content: item.content || event.message || t.student.replyFailed,
          }));
        }
      });
    } catch (error) {
      failed = true;
      const detail = error instanceof Error ? error.message : t.common.unknownError;
      const content = error instanceof ApiError && error.status === 429 ? t.student.slowDown : t.student.notSent(detail);
      patch(assistantId, (item) => ({ ...item, failed: true, content }));
    }
    setStage(null);
    setPhase(failed ? "error" : "idle");
    return !failed;
  }, [patch, phase, t]);

  const reset = useCallback(() => {
    sessionId.current = null;
    setMessages([]);
    setStage(null);
    setPhase("idle");
  }, []);

  return { messages, phase, stage, send, reset };
}
