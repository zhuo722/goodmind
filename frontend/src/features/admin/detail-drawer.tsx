"use client";

import { ArrowRightOutlined } from "@ant-design/icons";
import { Drawer } from "antd";
import { useApiResource } from "@/lib/use-api-resource";
import type { CaseNote, Conversation, Report, RiskCase } from "@/types/api";
import { Pip } from "./charts";
import { caseStatus, emotion, fullTime, intent, risk, roleLabel, shortTime } from "./labels";
import styles from "./admin.module.css";

export type Detail = { kind: "report"; report: Report } | { kind: "case"; item: RiskCase };

function Transcript({ sessionId }: { sessionId: string }) {
  const { data, error, loading } = useApiResource<Conversation>(`/api/admin/conversations/${encodeURIComponent(sessionId)}`);
  if (loading) return <p className={styles.quiet}>正在读取完整对话…</p>;
  if (error) return <p className={styles.errorLine}>无法读取对话：{error}</p>;
  if (!data?.messages.length) return <p className={styles.quiet}>这段对话还没有消息记录。</p>;
  return (
    <ol className={styles.transcript}>
      {data.messages.map((message, index) => {
        const role = message.role.toLowerCase();
        return (
          <li key={`${message.createdAt}-${index}`} data-role={role}>
            <span className={styles.transcriptMeta}>
              <strong>{roleLabel(message.role)}</strong>
              <span className="mono">{shortTime(message.createdAt)}</span>
            </span>
            <p>{message.content}</p>
          </li>
        );
      })}
    </ol>
  );
}

function ReportDetail({ report }: { report: Report }) {
  const facts = [
    { label: "风险", value: <Pip def={risk(report.riskLevel)} /> },
    { label: "情绪", value: <>{emotion(report.emotion).label} <span className="mono">{report.emotionScore?.toFixed(1)}</span></> },
    { label: "意图", value: intent(report.intent).label },
    { label: "置信度", value: <span className="mono">{Math.round((report.confidence || 0) * 100)}%</span> },
  ];
  return (
    <>
      <header className={styles.drawerHead}>
        <p className="mono">报告 #{report.id} · {fullTime(report.createdAt)}</p>
        <h2>{report.displayName || report.username}</h2>
      </header>
      <dl className={styles.facts}>
        {facts.map((fact) => (
          <div key={fact.label}><dt>{fact.label}</dt><dd>{fact.value}</dd></div>
        ))}
      </dl>
      <section className={styles.drawerSection}>
        <h3>评估摘要</h3>
        <blockquote className={styles.quote}>{report.summary || "—"}</blockquote>
      </section>
      <section className={styles.drawerSection}>
        <h3>完整对话 <span className="mono">{report.sessionId.slice(0, 8)}</span></h3>
        <Transcript sessionId={report.sessionId} />
      </section>
    </>
  );
}

function CaseDetail({ item, report, onOpenReport }: { item: RiskCase; report?: Report; onOpenReport: (report: Report) => void }) {
  const { data: notes, error, loading } = useApiResource<CaseNote[]>(`/api/admin/cases/${item.id}/notes`);
  const facts = [
    { label: "状态", value: <Pip def={caseStatus(item.status)} /> },
    { label: "风险", value: <Pip def={risk(item.riskLevel)} /> },
    { label: "负责人", value: item.owner || "未分配" },
    { label: "确认", value: item.acknowledgedBy ? `${item.acknowledgedBy} · ${shortTime(item.acknowledgedAt)}` : "尚未确认" },
  ];
  return (
    <>
      <header className={styles.drawerHead}>
        <p className="mono">个案 #{item.id} · 建档于 {fullTime(item.createdAt)}</p>
        <h2>{report ? report.displayName || report.username : `报告 #${item.reportId}`}</h2>
      </header>
      <dl className={styles.facts}>
        {facts.map((fact) => (
          <div key={fact.label}><dt>{fact.label}</dt><dd>{fact.value}</dd></div>
        ))}
      </dl>
      <section className={styles.drawerSection}>
        <h3>个案摘要</h3>
        <blockquote className={styles.quote}>{item.summary || "—"}</blockquote>
      </section>
      {item.handoffSummary ? (
        <section className={styles.drawerSection}>
          <h3>交接说明</h3>
          <p className={styles.prose}>{item.handoffSummary}</p>
        </section>
      ) : null}
      <section className={styles.drawerSection}>
        <h3>跟进记录 <span className="mono">{notes?.length ?? ""}</span></h3>
        {loading ? <p className={styles.quiet}>读取中…</p> : null}
        {error ? <p className={styles.errorLine}>{error}</p> : null}
        {notes && !notes.length ? <p className={styles.quiet}>还没有跟进记录。</p> : null}
        {notes?.length ? (
          <ol className={styles.notes}>
            {notes.map((note) => (
              <li key={note.id}>
                <span className="mono">{shortTime(note.createdAt)} · {note.actor}</span>
                <p>{note.note}</p>
              </li>
            ))}
          </ol>
        ) : null}
      </section>
      {report ? (
        <button type="button" className={styles.drawerLink} onClick={() => onOpenReport(report)}>
          查看来源报告与完整对话 <ArrowRightOutlined />
        </button>
      ) : null}
    </>
  );
}

interface DetailDrawerProps {
  detail: Detail | null;
  reports: Report[];
  onClose: () => void;
  onOpenReport: (report: Report) => void;
}

export function DetailDrawer({ detail, reports, onClose, onOpenReport }: DetailDrawerProps) {
  return (
    <Drawer open={detail !== null} onClose={onClose} size={620} destroyOnHidden title={null} closable={{ "aria-label": "关闭" }}>
      <div className={styles.drawer}>
        {detail?.kind === "report" ? <ReportDetail key={`r-${detail.report.id}`} report={detail.report} /> : null}
        {detail?.kind === "case" ? (
          <CaseDetail
            key={`c-${detail.item.id}`}
            item={detail.item}
            report={reports.find((report) => report.id === detail.item.reportId)}
            onOpenReport={onOpenReport}
          />
        ) : null}
      </div>
    </Drawer>
  );
}
