"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  BulbOutlined,
  CommentOutlined,
  HeartOutlined,
  LockOutlined,
  MoonOutlined,
  ReloadOutlined,
  RobotOutlined,
  SendOutlined,
  TeamOutlined,
  ThunderboltOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Alert, App as AntdApp, Avatar, Button, Card, Empty, Input, Popconfirm, Space, Typography } from "antd";
import type { TextAreaRef } from "antd/es/input/TextArea";
import { AppHeader } from "@/components/app-header";
import { StatusPill, type PillTone } from "@/components/status-pill";
import { apiFetch, apiJson, clearAuth, displayModel, isAdmin, readAuth } from "@/lib/api";
import { consumeSse } from "@/lib/sse";
import { useBodyClass } from "@/lib/use-body-class";
import type { AgentStatus, HealthStatus, Profile } from "@/types/api";

interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
}

type PillState = { text: string; tone: PillTone };

const quickPrompts = [
  { icon: <MoonOutlined />, title: "压力与睡眠", note: "总是紧绷或睡不好", text: "我最近压力很大，晚上总是睡不着。" },
  { icon: <ThunderboltOutlined />, title: "焦虑与考试", note: "心里乱，难以静下来", text: "我感觉很焦虑，考试前完全静不下来。" },
  { icon: <HeartOutlined />, title: "低落与孤独", note: "没力气，也不想说话", text: "我最近情绪很低落，不太想和别人说话。" },
  { icon: <TeamOutlined />, title: "关系与困扰", note: "家人、朋友或亲密关系", text: "我想聊聊最近和家人的矛盾。" },
];

const welcomePrompts = [
  ["最近有件事放不下", "最近发生了一件事，让我一直放不下。"],
  ["说不上来，但很累", "我说不上来原因，但最近总觉得很累。"],
  ["帮我整理一下情绪", "我想先整理一下现在的情绪。"],
];

function greetingForNow(): string {
  const hour = new Date().getHours();
  if (hour < 6) return "夜深了";
  if (hour < 11) return "早上好";
  if (hour < 14) return "中午好";
  if (hour < 18) return "下午好";
  return "晚上好";
}

export default function StudentPage() {
  useBodyClass("student-page");
  const router = useRouter();
  const { message: toast } = AntdApp.useApp();
  const messagesRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<TextAreaRef>(null);
  const nextId = useRef(1);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [freshStart, setFreshStart] = useState(false);
  const [service, setService] = useState<PillState>({ text: "正在连接", tone: "warn" });
  const [model, setModel] = useState<PillState>({ text: "读取模型", tone: "warn" });
  const [session, setSession] = useState<PillState>({ text: "可以开始", tone: "ok" });

  useEffect(() => {
    const auth = readAuth();
    if (!auth?.token) {
      router.replace("/");
      return;
    }
    void fetch("/actuator/health")
      .then((response) => response.json() as Promise<HealthStatus>)
      .then((health) => setService({ text: health.status === "UP" ? "服务正常" : `服务 ${health.status}`, tone: health.status === "UP" ? "ok" : "danger" }))
      .catch(() => setService({ text: "服务不可用", tone: "danger" }));

    void apiJson<Profile>("/api/profile")
      .then((currentProfile) => {
        if (isAdmin(currentProfile)) {
          router.replace("/admin");
          return;
        }
        setProfile(currentProfile);
        return apiJson<AgentStatus>("/api/agent/status");
      })
      .then((status) => {
        if (!status) return;
        setModel(status.realModelEnabled
          ? { text: `${status.provider} / ${displayModel(status.model)}`, tone: "ok" }
          : { text: "Mock 演示", tone: "warn" });
      })
      .catch(() => {
        clearAuth();
        router.replace("/");
      });
  }, [router]);

  useEffect(() => {
    const messageList = messagesRef.current;
    if (!messageList) return;
    messageList.scrollTo({
      top: messages.length ? messageList.scrollHeight : 0,
      behavior: messages.length ? "smooth" : "auto",
    });
  }, [messages]);

  function choosePrompt(text: string) {
    setDraft(text);
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || sending) return;
    setSending(true);
    setSession({ text: "正在思考", tone: "warn" });
    setDraft("");
    setFreshStart(false);
    const userId = nextId.current++;
    const assistantId = nextId.current++;
    setMessages((current) => [...current,
      { id: userId, role: "user", content },
      { id: assistantId, role: "assistant", content: "" },
    ]);
    let failed = false;
    try {
      const response = await apiFetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId, message: content }),
      });
      await consumeSse(response, (streamEvent) => {
        if (streamEvent.type === "meta") setSessionId(streamEvent.sessionId);
        if (streamEvent.type === "token") {
          setMessages((current) => current.map((item) => item.id === assistantId
            ? { ...item, content: item.content + (streamEvent.content || "") }
            : item));
        }
        if (streamEvent.type === "error") {
          failed = true;
          setMessages((current) => current.map((item) => item.id === assistantId && !item.content
            ? { ...item, content: streamEvent.message || "工具调用失败" }
            : item));
          setSession({ text: "回复异常", tone: "danger" });
        }
      });
      if (!failed) setSession({ text: "回复完成", tone: "ok" });
    } catch (error) {
      const detail = error instanceof Error ? error.message : "未知错误";
      setMessages((current) => current.map((item) => item.id === assistantId
        ? { ...item, content: `发送失败：${detail}` }
        : item));
      setSession({ text: "发送失败", tone: "danger" });
      void toast.error("消息发送失败，请检查服务状态后重试");
    } finally {
      setSending(false);
    }
  }

  function resetSession() {
    setSessionId(null);
    setMessages([]);
    setDraft("");
    setFreshStart(true);
    setSession({ text: "可以开始", tone: "ok" });
    requestAnimationFrame(() => inputRef.current?.focus());
    void toast.success("已创建一段新会话");
  }

  function logout() {
    clearAuth();
    router.push("/");
  }

  const displayName = profile?.displayName === "Demo Student"
    ? "Student"
    : profile?.displayName || profile?.username || "同学";

  return (
    <div className="page-frame">
      <AppHeader kind="student" account={displayName} service={service} model={model} onLogout={logout} />
      <main className="student-shell">
        <aside className="student-sidebar">
          <Card className="companion-card" variant="borderless">
            <div className="companion-image" />
            <div className="companion-overlay">
              <span className="section-kicker">YOUR SAFE SPACE</span>
              <Typography.Title level={3}>此刻，给自己一点空间</Typography.Title>
              <Typography.Text>不用组织好语言，从最真实的一句话开始就好。</Typography.Text>
            </div>
          </Card>

          <Card className="checkin-card" title={<div><span className="section-kicker">QUICK CHECK-IN</span><strong>最近感觉怎么样？</strong></div>} extra={<Typography.Text type="secondary">选择一个开始</Typography.Text>}>
            <div className="prompt-grid">
              {quickPrompts.map((prompt) => (
                <button type="button" className="prompt-button" key={prompt.title} onClick={() => choosePrompt(prompt.text)}>
                  <Avatar className="prompt-icon" icon={prompt.icon} />
                  <span><strong>{prompt.title}</strong><small>{prompt.note}</small></span>
                </button>
              ))}
            </div>
          </Card>

          <Alert
            className="boundary-alert"
            showIcon
            icon={<HeartOutlined />}
            type="success"
            title="温和、私密、有边界"
            description="对话用于心理支持，不替代专业诊断；紧急危险时请立即联系现实支持。"
          />
        </aside>

        <Card className="chat-card" variant="borderless">
          <div className="chat-header">
            <Space size={12}>
              <Avatar className="assistant-avatar" size={48} icon={<RobotOutlined />} />
              <div>
                <span className="section-kicker">MINDBRIDGE COMPANION</span>
                <Typography.Title level={3}>{greetingForNow()}，{displayName}</Typography.Title>
                <Typography.Text type="secondary">我会认真听，也会陪你一起找到下一小步。</Typography.Text>
              </div>
            </Space>
            <StatusPill {...session} />
          </div>

          <div className="trust-strip"><span><HeartOutlined /> 耐心倾听</span><span><LockOutlined /> 尊重隐私</span><span><BulbOutlined /> 找到下一小步</span></div>

          <div ref={messagesRef} className="message-list" aria-live="polite">
            {!messages.length ? (
              <Empty
                image={<CommentOutlined className="empty-chat-icon" />}
                description={<div><strong>{freshStart ? "新会话已经准备好" : "你不需要把一切都说清楚"}</strong><p>{freshStart ? "从此刻最想说的一件事重新开始。" : "可以说压力、睡眠、关系或考试，也可以只写下最卡住你的那句话。"}</p></div>}
              >
                {!freshStart ? <Space wrap className="welcome-prompts">{welcomePrompts.map(([label, text]) => <Button key={label} onClick={() => choosePrompt(text)}>{label}</Button>)}</Space> : null}
              </Empty>
            ) : messages.map((item) => (
              <article className={`chat-message ${item.role}`} key={item.id}>
                <Avatar size={34} icon={item.role === "user" ? <UserOutlined /> : <RobotOutlined />} />
                <div><span>{item.role === "user" ? "我" : "MindBridge"}</span><div className="message-bubble">{item.content || <Space><BulbOutlined />正在组织回应…</Space>}</div></div>
              </article>
            ))}
          </div>

          <form className="chat-composer" onSubmit={sendMessage}>
            <div className="composer-input">
              <Input.TextArea
                ref={inputRef}
                maxLength={1000}
                autoSize={{ minRows: 3, maxRows: 6 }}
                placeholder="慢慢写，我在这里听着……"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
              />
              <span className="composer-count" aria-live="polite">{draft.length} / 1000</span>
            </div>
            <div className="composer-actions">
              <Typography.Text className="composer-hint" type="secondary">你的表达不需要完美，Enter 可以换行</Typography.Text>
              <Space>
                <Popconfirm title="重新开始一段对话？" description="当前页面中的消息将被清空。" onConfirm={resetSession} disabled={!messages.length}>
                  <Button icon={<ReloadOutlined />} disabled={!messages.length}>重新开始</Button>
                </Popconfirm>
                <Button type="primary" htmlType="submit" icon={<SendOutlined />} loading={sending} disabled={!draft.trim()}>发送</Button>
              </Space>
            </div>
          </form>
        </Card>
      </main>
    </div>
  );
}
