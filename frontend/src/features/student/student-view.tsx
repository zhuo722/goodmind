"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { ArrowRightOutlined, EditOutlined, LogoutOutlined, MenuOutlined } from "@ant-design/icons";
import { App as AntdApp, Drawer, Popconfirm } from "antd";
import type { TextAreaRef } from "antd/es/input/TextArea";
import { BrandMark } from "@/components/brand-mark";
import { StatusDot, type StatusState } from "@/components/status-dot";
import { useLogout, useRoleSession, useServiceHealth } from "@/lib/session";
import { Breathing } from "./breathing";
import { ChatThread } from "./chat-thread";
import { Composer } from "./composer";
import { greetingForHour, helplines, starters, weathers } from "./content";
import { useChat } from "./use-chat";
import { WeatherIcon } from "./weather-icon";
import styles from "./student.module.css";

const noopSubscribe = () => () => {};

/** Client-only clock values; the server snapshot is a neutral placeholder to avoid hydration drift. */
function useClientValue<T>(read: () => T, fallback: T): T {
  return useSyncExternalStore(noopSubscribe, read, () => fallback);
}

const readHour = () => new Date().getHours();
const readDateLabel = () => new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric", weekday: "long" }).format(new Date());

interface RailProps {
  name: string;
  service: StatusState;
  model: StatusState;
  hasMessages: boolean;
  onNewChat: () => void;
  onWeather: (line: string) => void;
  onBreathe: () => void;
  onLogout: () => void;
}

function Rail({ name, service, model, hasMessages, onNewChat, onWeather, onBreathe, onLogout }: RailProps) {
  return (
    <div className={styles.railInner}>
      <BrandMark size={26} withWordmark />

      {hasMessages ? (
        <Popconfirm title="开始一段新对话？" description="当前对话会从页面上清空。" okText="开始" cancelText="再想想" onConfirm={onNewChat}>
          <button type="button" className={styles.newChat}><EditOutlined /> 新的对话</button>
        </Popconfirm>
      ) : (
        <button type="button" className={styles.newChat} onClick={onNewChat}><EditOutlined /> 新的对话</button>
      )}

      <section className={styles.railBlock} aria-labelledby="weather-title">
        <h2 id="weather-title" className={styles.railTitle}>此刻心里的天气</h2>
        <div className={styles.weatherRow}>
          {weathers.map((weather) => (
            <button key={weather.key} type="button" className={styles.weather} onClick={() => onWeather(weather.line)} title={weather.line}>
              <WeatherIcon kind={weather.key} />
              <span>{weather.label}</span>
            </button>
          ))}
        </div>
      </section>

      <section className={styles.railBlock}>
        <button type="button" className={styles.breatheCard} onClick={onBreathe}>
          <span className={styles.breatheOrb} aria-hidden="true" />
          <span>
            <strong>一分钟呼吸</strong>
            <small>先让身体慢下来</small>
          </span>
          <ArrowRightOutlined />
        </button>
      </section>

      <section className={`${styles.railBlock} ${styles.help}`} aria-labelledby="help-title">
        <h2 id="help-title" className={styles.railTitle}>需要立刻和人说话？</h2>
        {helplines.map((line) => (
          <a key={line.tel} href={`tel:${line.tel}`} className={styles.helpLine}>
            <span>{line.name}<small>{line.note}</small></span>
            <strong className="mono">{line.number}</strong>
          </a>
        ))}
      </section>

      <footer className={styles.account}>
        <div className={styles.accountRow}>
          <span className={styles.avatar} aria-hidden="true">{name.slice(0, 1).toUpperCase()}</span>
          <strong>{name}</strong>
          <button type="button" className={styles.iconButton} onClick={onLogout} aria-label="退出登录" title="退出登录">
            <LogoutOutlined />
          </button>
        </div>
        <StatusDot {...service} />
        <StatusDot {...model} />
      </footer>
    </div>
  );
}

export function StudentView() {
  const { message: toast } = AntdApp.useApp();
  const { profile, model } = useRoleSession("student");
  const service = useServiceHealth();
  const logout = useLogout();
  const chat = useChat();
  const [draft, setDraft] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [breathing, setBreathing] = useState(false);
  const inputRef = useRef<TextAreaRef>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const hour = useClientValue(readHour, -1);
  const dateLabel = useClientValue(readDateLabel, "");

  const streaming = chat.phase === "streaming";
  const hasMessages = chat.messages.length > 0;
  const name = profile?.displayName === "Demo Student" ? "Student" : profile?.displayName || profile?.username || "同学";
  const lastLength = chat.messages.at(-1)?.content.length ?? 0;

  useEffect(() => {
    const node = scrollRef.current;
    if (node && hasMessages) node.scrollTo({ top: node.scrollHeight, behavior: "smooth" });
  }, [chat.messages.length, lastLength, hasMessages]);

  function focusComposer() {
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  function prefill(text: string) {
    setDraft(text);
    setMenuOpen(false);
    focusComposer();
  }

  async function submit() {
    const text = draft;
    setDraft("");
    const ok = await chat.send(text);
    if (!ok) void toast.error("这条消息没有顺利送达，可以稍后再试一次。");
    focusComposer();
  }

  function newChat() {
    chat.reset();
    setDraft("");
    setMenuOpen(false);
    focusComposer();
  }

  const rail = (
    <Rail
      name={name}
      service={service}
      model={model}
      hasMessages={hasMessages}
      onNewChat={newChat}
      onWeather={prefill}
      onBreathe={() => {
        setMenuOpen(false);
        setBreathing(true);
      }}
      onLogout={logout}
    />
  );

  const composer = (
    <Composer ref={inputRef} value={draft} busy={streaming} docked={hasMessages} onChange={setDraft} onSubmit={() => void submit()} />
  );

  return (
    <div className={styles.shell}>
      <aside className={styles.rail}>{rail}</aside>

      <Drawer
        placement="left"
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        size={320}
        closable={false}
        styles={{ body: { padding: 0 } }}
      >
        {rail}
      </Drawer>

      <main className={styles.stage}>
        <header className={styles.topbar}>
          <button type="button" className={`${styles.iconButton} ${styles.menuButton}`} onClick={() => setMenuOpen(true)} aria-label="打开菜单">
            <MenuOutlined />
          </button>
          <span className={styles.topbarTitle}>
            {hasMessages ? `这段对话 · ${Math.ceil(chat.messages.length / 2)} 轮` : "新的对话"}
          </span>
          <span className={styles.privacy}>仅你和 GoodMind 可见</span>
        </header>

        {hasMessages ? (
          <>
            <div ref={scrollRef} className={styles.scroll}>
              <ChatThread messages={chat.messages} streaming={streaming} />
            </div>
            <div className={styles.dock}>
              {composer}
              <p className={styles.disclaimer}>GoodMind 会犯错，也不能替代专业帮助。感到危险时请拨打 995，或 SOS 1767。</p>
            </div>
          </>
        ) : (
          <div className={styles.welcome}>
            <p className={`${styles.date} mono`}>{dateLabel || " "}</p>
            <h1 className={styles.greeting}>
              {greetingForHour(hour)}，{name}。
              <span>今天心里装着什么？</span>
            </h1>
            {composer}
            <div className={styles.starters}>
              <p className={styles.startersLabel}>或者，从这里开始</p>
              <ul>
                {starters.map((starter, index) => (
                  <li key={starter.title}>
                    <button type="button" onClick={() => prefill(starter.text)}>
                      <span className="mono">0{index + 1}</span>
                      <strong>{starter.title}</strong>
                      <small>{starter.note}</small>
                      <ArrowRightOutlined />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </main>

      {breathing ? <Breathing onClose={() => setBreathing(false)} /> : null}
    </div>
  );
}
