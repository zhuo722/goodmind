import type { ToolRecord } from "@/types/api";
import { useI18n } from "@/lib/i18n";
import { toneColor, useLabels } from "./labels";
import styles from "./admin.module.css";

function Log({ title, note, records, kind }: { title: string; note: string; records: ToolRecord[]; kind: "excel" | "alert" }) {
  const t = useI18n();
  const L = useLabels();
  const d = t.admin.delivery;
  const ok = records.filter((item) => item.status === "SUCCESS").length;
  return (
    <section className={styles.log}>
      <header className={styles.panelHead}>
        <h2>{title}</h2>
        <span className="mono">{d.delivered(ok, records.length)}</span>
      </header>
      <p className={styles.logNote}>{note}</p>
      {records.length ? (
        <ol className={styles.logLines}>
          {records.map((item) => {
            const status = L.toolStatus(item.status);
            return (
              <li key={`${kind}-${item.id}`}>
                <span className="mono">{L.shortTime(item.createdAt)}</span>
                <i style={{ background: toneColor[status.tone] }} title={status.label} />
                <div>
                  <p>
                    <span className="mono">{d.report(item.reportId)}</span>
                    {kind === "alert" ? <span> → {item.channel || d.notification} · {item.recipient || d.noRecipient}</span> : null}
                  </p>
                  <small>{item.message || status.label}{kind === "excel" && item.filePath ? ` · ${item.filePath}` : ""}</small>
                </div>
              </li>
            );
          })}
        </ol>
      ) : <p className={styles.quiet}>{d.none}</p>}
    </section>
  );
}

export function DeliveryView({ excel, alerts }: { excel: ToolRecord[]; alerts: ToolRecord[] }) {
  const d = useI18n().admin.delivery;
  return (
    <div className={styles.logs}>
      <Log title={d.alertsTitle} note={d.alertsNote} records={alerts} kind="alert" />
      <Log title={d.ledgerTitle} note={d.ledgerNote} records={excel} kind="excel" />
    </div>
  );
}
