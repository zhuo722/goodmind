import type { ToolRecord } from "@/types/api";
import { shortTime, toneColor, toolStatus } from "./labels";
import styles from "./admin.module.css";

function Log({ title, note, records, kind }: { title: string; note: string; records: ToolRecord[]; kind: "excel" | "alert" }) {
  const ok = records.filter((item) => item.status === "SUCCESS").length;
  return (
    <section className={styles.log}>
      <header className={styles.panelHead}>
        <h2>{title}</h2>
        <span className="mono">{ok}/{records.length} 成功</span>
      </header>
      <p className={styles.logNote}>{note}</p>
      {records.length ? (
        <ol className={styles.logLines}>
          {records.map((item) => {
            const status = toolStatus(item.status);
            return (
              <li key={`${kind}-${item.id}`}>
                <span className="mono">{shortTime(item.createdAt)}</span>
                <i style={{ background: toneColor[status.tone] }} title={status.label} />
                <div>
                  <p>
                    <span className="mono">报告 #{item.reportId}</span>
                    {kind === "alert" ? <span> → {item.channel || "通知"} · {item.recipient || "未配置接收人"}</span> : null}
                  </p>
                  <small>{item.message || status.label}{kind === "excel" && item.filePath ? ` · ${item.filePath}` : ""}</small>
                </div>
              </li>
            );
          })}
        </ol>
      ) : <p className={styles.quiet}>暂无记录</p>}
    </section>
  );
}

export function DeliveryView({ excel, alerts }: { excel: ToolRecord[]; alerts: ToolRecord[] }) {
  return (
    <div className={styles.logs}>
      <Log title="风险预警" note="高风险报告触发的通知投递" records={alerts} kind="alert" />
      <Log title="Excel 台账" note="每份报告写入风险台账的结果" records={excel} kind="excel" />
    </div>
  );
}
