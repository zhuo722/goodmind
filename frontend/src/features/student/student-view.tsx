"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { ArrowRightOutlined, EditOutlined, LogoutOutlined, MenuOutlined } from "@ant-design/icons";
import { App as AntdApp, Drawer, Popconfirm } from "antd";
import type { TextAreaRef } from "antd/es/input/TextArea";
import { Aura } from "@/components/aura";
import { AuraOrb } from "@/components/aura-orb";
import { BrandMark } from "@/components/brand-mark";
import { LanguageToggle } from "@/components/language-toggle";
import { StatusDot, type StatusState } from "@/components/status-dot";
import { useI18n } from "@/lib/i18n";
import { useLogout, useRoleSession, useServiceHealth } from "@/lib/session";
import { Breathing } from "./breathing";
import { ChatThread } from "./chat-thread";
import { Composer } from "./composer";
import { greetingName, helplines, weatherKeys } from "./content";
import { useChat } from "./use-chat";
import { WeatherIcon } from "./weather-icon";
import styles from "./student.module.css";

const noopSubscribe = () => () => {};

/** Client-only clock values; the server snapshot is a neutral placeholder to avoid hydration drift. */
function useClientValue<T>(read: () => T, fallback: T): T {
  return useSyncExternalStore(noopSubscribe, read, () => fallback);
}

const readHour = () => new Date().getHours();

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
  const t = useI18n();
  return (
    <div className={styles.railInner}>
      <BrandMark size={26} withWordmark />

      {hasMessages ? (
        <Popconfirm title={t.student.newChatConfirm} description={t.student.newChatConfirmBody} okText={t.student.newChatOk} cancelText={t.student.newChatCancel} onConfirm={onNewChat}>
          <button type="button" className={styles.newChat}><EditOutlined /> {t.student.newConversation}</button>
        </Popconfirm>
      ) : (
        <button type="button" className={styles.newChat} onClick={onNewChat}><EditOutlined /> {t.student.newConversation}</button>
      )}

      <section className={styles.railBlock} aria-labelledby="weather-title">
        <h2 id="weather-title" className={styles.railTitle}>{t.student.weatherTitle}</h2>
        <div className={styles.weatherRow}>
          {weatherKeys.map((key) => {
            const weather = t.student.weathers[key];
            return (
              <button key={key} type="button" className={styles.weather} onClick={() => onWeather(weather.line)} title={weather.line}>
                <WeatherIcon kind={key} />
                <span>{weather.label}</span>
              </button>
            );
          })}
        </div>
      </section>

      <section className={styles.railBlock}>
        <button type="button" className={styles.breatheCard} onClick={onBreathe}>
          <AuraOrb size={30} state="idle" />
          <span>
            <strong>{t.student.breatheTitle}</strong>
            <small>{t.student.breatheNote}</small>
          </span>
          <ArrowRightOutlined />
        </button>
      </section>

      <section className={`${styles.railBlock} ${styles.help}`} aria-labelledby="help-title">
        <h2 id="help-title" className={styles.railTitle}>{t.student.helpTitle}</h2>
        {helplines.map((line) => (
          <a key={line.tel} href={`tel:${line.tel}`} className={styles.helpLine}>
            <span>{t.student.helplines[line.key].name}<small>{t.student.helplines[line.key].note}</small></span>
            <strong className="mono">{line.number}</strong>
          </a>
        ))}
      </section>

      <footer className={styles.account}>
        <div className={styles.accountRow}>
          <span className={styles.avatar} aria-hidden="true">{name.slice(0, 1).toUpperCase()}</span>
          <strong>{name}</strong>
          <button type="button" className={styles.iconButton} onClick={onLogout} aria-label={t.common.signOut} title={t.common.signOut}>
            <LogoutOutlined />
          </button>
        </div>
        <StatusDot {...service} />
        <StatusDot {...model} />
        <LanguageToggle className={styles.language} />
      </footer>
    </div>
  );
}

export function StudentView() {
  const t = useI18n();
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
  const dateLabel = useClientValue(
    () => new Intl.DateTimeFormat(t.dateLocale, { weekday: "long", day: "numeric", month: "long" }).format(new Date()),
    "",
  );

  const streaming = chat.phase === "streaming";
  const hasMessages = chat.messages.length > 0;
  const name = profile?.displayName === "Demo Student" ? "Student" : profile?.displayName || profile?.username || "Student";
  const firstName = greetingName(profile?.displayName, profile?.username);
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
    if (!ok) void toast.error(t.student.sendFailed);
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

      <main className={styles.stage} data-mode={hasMessages ? "chat" : "welcome"}>
        <Aura className={styles.stageAura} energy={streaming ? 1 : 0} />
        <header className={styles.topbar}>
          <button type="button" className={`${styles.iconButton} ${styles.menuButton}`} onClick={() => setMenuOpen(true)} aria-label={t.student.openMenu}>
            <MenuOutlined />
          </button>
          <span className={styles.topbarTitle}>
            {hasMessages ? t.student.turns(Math.ceil(chat.messages.length / 2)) : t.student.newConversation}
          </span>
          <span className={styles.privacy}>{t.student.privacy}</span>
        </header>

        {hasMessages ? (
          <>
            <div ref={scrollRef} className={styles.scroll}>
              <ChatThread messages={chat.messages} streaming={streaming} stage={chat.stage} />
            </div>
            <div className={styles.dock}>
              {composer}
              <p className={styles.disclaimer}>{t.student.disclaimer}</p>
            </div>
          </>
        ) : (
          <div className={styles.welcome}>
            <AuraOrb size={72} state="idle" className={styles.welcomeOrb} />
            <p className={`${styles.date} mono`}>{dateLabel || " "}</p>
            <h1 className={styles.greeting}>
              {t.student.greetingLine(t.student.greeting(hour), firstName)}
              <span>{t.student.prompt}</span>
            </h1>
            {composer}
            <div className={styles.starters}>
              <p className={styles.startersLabel}>{t.student.startersLabel}</p>
              <ul>
                {t.student.starters.map((starter, index) => (
                  <li key={index}>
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
