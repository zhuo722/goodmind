import styles from "./status-dot.module.css";

export type StatusTone = "ok" | "pending" | "down";

export interface StatusState {
  text: string;
  tone: StatusTone;
}

export function StatusDot({ text, tone }: StatusState) {
  return (
    <span className={styles.status} data-tone={tone}>
      <span className={styles.dot} aria-hidden="true" />
      {text}
    </span>
  );
}
