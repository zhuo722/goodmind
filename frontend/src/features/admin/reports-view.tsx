"use client";

import { useDeferredValue, useState } from "react";
import { SearchOutlined } from "@ant-design/icons";
import type { Report } from "@/types/api";
import { Pip } from "./charts";
import { useI18n } from "@/lib/i18n";
import { useLabels } from "./labels";
import styles from "./admin.module.css";

interface ReportsViewProps {
  reports: Report[];
  activeId: number | null;
  onOpen: (report: Report) => void;
}

export function ReportsView({ reports, activeId, onOpen }: ReportsViewProps) {
  const t = useI18n();
  const L = useLabels();
  const r = t.admin.reports;
  const [level, setLevel] = useState<string>("ALL");
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query.trim().toLowerCase());

  const filtered = reports.filter((report) => {
    if (level !== "ALL" && report.riskLevel !== level) return false;
    if (!deferredQuery) return true;
    return [report.displayName, report.username, report.summary, report.content]
      .some((field) => field?.toLowerCase().includes(deferredQuery));
  });

  const filters = [{ key: "ALL", label: r.all, count: reports.length }, ...L.riskDefs.map((def) => ({
    key: def.key, label: def.label, count: reports.filter((item) => item.riskLevel === def.key).length,
  }))];

  return (
    <div className={styles.viewBody}>
      <div className={styles.toolbar}>
        <div className={styles.chips} role="tablist" aria-label={r.filterAria}>
          {filters.map((filter) => (
            <button
              key={filter.key}
              type="button"
              role="tab"
              aria-selected={level === filter.key}
              className={level === filter.key ? styles.chipActive : styles.chip}
              onClick={() => setLevel(filter.key)}
            >
              {filter.label}<span className="mono">{filter.count}</span>
            </button>
          ))}
        </div>
        <label className={styles.search}>
          <SearchOutlined />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={r.search} />
        </label>
      </div>

      {filtered.length ? (
        <div className={styles.table} role="table" aria-label={r.tableAria}>
          <div className={styles.tableHead} role="row">
            <span role="columnheader">{r.student}</span>
            <span role="columnheader">{r.summary}</span>
            <span role="columnheader">{r.emotionIntent}</span>
            <span role="columnheader">{r.confidence}</span>
            <span role="columnheader">{r.risk}</span>
          </div>
          {filtered.map((report) => (
            <button
              key={report.id}
              type="button"
              role="row"
              className={styles.tableRow}
              data-active={activeId === report.id || undefined}
              data-risk={report.riskLevel}
              onClick={() => onOpen(report)}
            >
              <span role="cell" className={styles.cellWho}>
                <strong>{report.displayName || report.username || r.unknownStudent}</strong>
                <small className="mono">#{report.id} · {L.shortTime(report.createdAt)}</small>
              </span>
              <span role="cell" className={styles.cellSummary}>{report.summary || report.content}</span>
              <span role="cell" className={styles.cellTags}>
                <span>{L.emotion(report.emotion).label}</span>
                <span>{L.intent(report.intent).label}</span>
              </span>
              <span role="cell" className="mono">{Math.round((report.confidence || 0) * 100)}%</span>
              <span role="cell"><Pip def={L.risk(report.riskLevel)} /></span>
            </button>
          ))}
        </div>
      ) : (
        <p className={styles.quiet}>{reports.length ? r.noMatch : r.none}</p>
      )}
    </div>
  );
}
