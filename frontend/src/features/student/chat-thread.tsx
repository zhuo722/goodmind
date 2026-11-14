import { BrandMark } from "@/components/brand-mark";
import type { ChatMessage } from "./use-chat";
import styles from "./student.module.css";

function Paragraphs({ text }: { text: string }) {
  return text
    .split(/\n{2,}/)
    .map((block, index) => <p key={index}>{block}</p>);
}

export function ChatThread({ messages, streaming }: { messages: ChatMessage[]; streaming: boolean }) {
  const lastId = messages.at(-1)?.id;
  return (
    <ol className={styles.thread} aria-live="polite" aria-busy={streaming}>
      {messages.map((message) => {
        if (message.role === "user") {
          return (
            <li key={message.id} className={styles.userTurn}>
              <span className="visually-hidden">我说：</span>
              <div className={styles.userBubble}>{message.content}</div>
            </li>
          );
        }
        const live = streaming && message.id === lastId;
        return (
          <li key={message.id} className={styles.assistantTurn} data-failed={message.failed || undefined}>
            <span className={styles.assistantMark} aria-hidden="true"><BrandMark size={22} /></span>
            <span className="visually-hidden">GoodMind 回应：</span>
            {message.content ? (
              <div className={styles.assistantText} data-live={live || undefined}>
                <Paragraphs text={message.content} />
              </div>
            ) : (
              <div className={styles.thinking}>
                <span /><span /><span />
                <em>在想怎么回应你</em>
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
