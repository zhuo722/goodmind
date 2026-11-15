import { AuraOrb } from "@/components/aura-orb";
import { useI18n } from "@/lib/i18n";
import type { ChatStage } from "@/types/api";
import type { ChatMessage } from "./use-chat";
import styles from "./student.module.css";

function Paragraphs({ text }: { text: string }) {
  return text
    .split(/\n{2,}/)
    .map((block, index) => <p key={index}>{block}</p>);
}

export function ChatThread({ messages, streaming, stage }: { messages: ChatMessage[]; streaming: boolean; stage: ChatStage | null }) {
  const t = useI18n();
  const lastId = messages.at(-1)?.id;
  return (
    <ol className={styles.thread} aria-live="polite" aria-busy={streaming}>
      {messages.map((message) => {
        if (message.role === "user") {
          return (
            <li key={message.id} className={styles.userTurn}>
              <span className="visually-hidden">{t.student.youSaid}</span>
              <div className={styles.userBubble}>{message.content}</div>
            </li>
          );
        }
        const live = streaming && message.id === lastId;
        return (
          <li key={message.id} className={styles.assistantTurn} data-failed={message.failed || undefined}>
            <span className={styles.assistantMark} aria-hidden="true">
              <AuraOrb size={24} state={live ? (message.content ? "speaking" : "thinking") : "still"} />
            </span>
            <span className="visually-hidden">{t.student.gmReplied}</span>
            {message.content ? (
              <div className={styles.assistantText} data-live={live || undefined}>
                <Paragraphs text={message.content} />
              </div>
            ) : (
              <div className={styles.thinking}>
                <em key={stage ?? "idle"}>{stage ? t.student.stages[stage] : t.student.thinking}</em>
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
