"use client";

import { ArrowRightOutlined } from "@ant-design/icons";
import { Button, Drawer, Input } from "antd";
import { useState, type FormEvent } from "react";
import { apiJson } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useApiResource } from "@/lib/use-api-resource";
import type { CaseNote, Conversation, Report, RiskCase } from "@/types/api";
import { Pip } from "./charts";
import { useLabels } from "./labels";
import styles from "./admin.module.css";

export type Detail = { kind: "report"; report: Report } | { kind: "case"; item: RiskCase };

function Transcript({ sessionId }: { sessionId: string }) {
  const d = useI18n().admin.drawer;
  const L = useLabels();
  const { data, error, loading } = useApiResource<Conversation>(`/api/admin/conversations/${encodeURIComponent(sessionId)}`);
  if (loading) return <p className={styles.quiet}>{d.loading}</p>;
  if (error) return <p className={styles.errorLine}>{d.loadFailed(error)}</p>;
  if (!data?.messages.length) return <p className={styles.quiet}>{d.empty}</p>;
  return (
    <ol className={styles.transcript}>
      {data.messages.map((message, index) => {
        const role = message.role.toLowerCase();
        return (
          <li key={`${message.createdAt}-${index}`} data-role={role}>
            <span className={styles.transcriptMeta}>
              <strong>{L.roleLabel(message.role)}</strong>
              <span className="mono">{L.shortTime(message.createdAt)}</span>
            </span>
            <p>{message.content}</p>
          </li>
        );
      })}
    </ol>
  );
}

function ReportDetail({ report }: { report: Report }) {
  const d = useI18n().admin.drawer;
  const L = useLabels();
  const facts = [
    { label: d.risk, value: <Pip def={L.risk(report.riskLevel)} /> },
    { label: d.emotion, value: <>{L.emotion(report.emotion).label} <span className="mono">{report.emotionScore?.toFixed(1)}</span></> },
    { label: d.intent, value: L.intent(report.intent).label },
    { label: d.confidence, value: <span className="mono">{Math.round((report.confidence || 0) * 100)}%</span> },
  ];
  return (
    <>
      <header className={styles.drawerHead}>
        <p className="mono">{d.report(report.id, L.fullTime(report.createdAt))}</p>
        <h2>{report.displayName || report.username}</h2>
      </header>
      <dl className={styles.facts}>
        {facts.map((fact) => (
          <div key={fact.label}><dt>{fact.label}</dt><dd>{fact.value}</dd></div>
        ))}
      </dl>
      <section className={styles.drawerSection}>
        <h3>{d.assessment}</h3>
        <blockquote className={styles.quote}>{report.summary || "—"}</blockquote>
      </section>
      <section className={styles.drawerSection}>
        <h3>{d.transcript} <span className="mono">{report.sessionId.slice(0, 8)}</span></h3>
        <Transcript sessionId={report.sessionId} />
      </section>
    </>
  );
}

function FollowUpForm({ item, onSaved }: { item: RiskCase; onSaved: (item: RiskCase) => void }) {
  const d = useI18n().admin.drawer;
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!note.trim() || saving) return;
    setSaving(true);
    setError("");
    try {
      const updated = await apiJson<RiskCase>(`/api/admin/cases/${item.id}/follow-ups`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ note: note.trim() }),
      });
      setNote("");
      onSaved(updated);
    } catch (reason: unknown) {
      setError(d.followUpFailed(reason instanceof Error ? reason.message : String(reason)));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className={styles.followUp} onSubmit={submit}>
      <label htmlFor={`follow-up-${item.id}`}>{d.followUpLabel}</label>
      <Input.TextArea
        id={`follow-up-${item.id}`}
        value={note}
        onChange={(event) => setNote(event.target.value)}
        placeholder={d.followUpPlaceholder}
        autoSize={{ minRows: 2, maxRows: 6 }}
        maxLength={2000}
      />
      {error ? <p className={styles.errorLine}>{error}</p> : null}
      <div className={styles.followUpFoot}>
        <small>{item.followedUpBy ? "" : d.followUpFirstHint}</small>
        <Button type="primary" htmlType="submit" loading={saving} disabled={!note.trim()}>
          {d.followUpSubmit}
        </Button>
      </div>
    </form>
  );
}

function CaseDetail({ item, report, onOpenReport, onCaseUpdated }: {
  item: RiskCase;
  report?: Report;
  onOpenReport: (report: Report) => void;
  onCaseUpdated: (item: RiskCase) => void;
}) {
  const d = useI18n().admin.drawer;
  const L = useLabels();
  // updatedAt changes with every follow-up, so the log refetches after a save.
  const { data: notes, error, loading } = useApiResource<CaseNote[]>(`/api/admin/cases/${item.id}/notes?at=${encodeURIComponent(item.updatedAt)}`);
  const facts = [
    { label: d.status, value: <Pip def={L.caseStatus(item.status)} /> },
    { label: d.risk, value: <Pip def={L.risk(item.riskLevel)} /> },
    { label: d.followedUpBy, value: item.followedUpBy ? `${item.followedUpBy} · ${L.shortTime(item.followedUpAt)}` : d.notYet },
  ];
  return (
    <>
      <header className={styles.drawerHead}>
        <p className="mono">{d.caseOpened(item.id, L.fullTime(item.createdAt))}</p>
        <h2>{report ? report.displayName || report.username : d.reportFallback(item.reportId)}</h2>
      </header>
      <dl className={styles.facts}>
        {facts.map((fact) => (
          <div key={fact.label}><dt>{fact.label}</dt><dd>{fact.value}</dd></div>
        ))}
      </dl>
      <section className={styles.drawerSection}>
        <h3>{d.caseSummary}</h3>
        <blockquote className={styles.quote}>{item.summary || "—"}</blockquote>
      </section>
      {item.handoffSummary ? (
        <section className={styles.drawerSection}>
          <h3>{d.handoff}</h3>
          <p className={styles.prose}>{item.handoffSummary}</p>
        </section>
      ) : null}
      <section className={styles.drawerSection}>
        <h3>{d.notes} <span className="mono">{notes?.length ?? ""}</span></h3>
        {loading ? <p className={styles.quiet}>{d.notesLoading}</p> : null}
        {error ? <p className={styles.errorLine}>{error}</p> : null}
        {notes && !notes.length ? <p className={styles.quiet}>{d.notesEmpty}</p> : null}
        {notes?.length ? (
          <ol className={styles.notes}>
            {notes.map((note) => (
              <li key={note.id}>
                <span className="mono">{L.shortTime(note.createdAt)} · {note.actor}</span>
                <p>{note.note}</p>
              </li>
            ))}
          </ol>
        ) : null}
        <FollowUpForm item={item} onSaved={onCaseUpdated} />
      </section>
      {report ? (
        <button type="button" className={styles.drawerLink} onClick={() => onOpenReport(report)}>
          {d.openSource} <ArrowRightOutlined />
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
  onCaseUpdated: (item: RiskCase) => void;
}

export function DetailDrawer({ detail, reports, onClose, onOpenReport, onCaseUpdated }: DetailDrawerProps) {
  const t = useI18n();
  return (
    <Drawer open={detail !== null} onClose={onClose} size={620} destroyOnHidden title={null} closable={{ "aria-label": t.common.close }}>
      <div className={styles.drawer}>
        {detail?.kind === "report" ? <ReportDetail key={`r-${detail.report.id}`} report={detail.report} /> : null}
        {detail?.kind === "case" ? (
          <CaseDetail
            key={`c-${detail.item.id}`}
            item={detail.item}
            report={reports.find((report) => report.id === detail.item.reportId)}
            onOpenReport={onOpenReport}
            onCaseUpdated={onCaseUpdated}
          />
        ) : null}
      </div>
    </Drawer>
  );
}
