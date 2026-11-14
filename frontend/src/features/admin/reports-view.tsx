"use client";

import { useDeferredValue, useState } from "react";
import { SearchOutlined } from "@ant-design/icons";
import type { Report } from "@/types/api";
import { Pip } from "./charts";
import { emotion, intent, risk, riskDefs, shortTime } from "./labels";
import styles from "./admin.module.css";

interface ReportsViewProps {
  reports: Report[];
  activeId: number | null;
  onOpen: (report: Report) => void;
}

export function ReportsView({ reports, activeId, onOpen }: ReportsViewProps) {
  const [level, setLevel] = useState<string>("ALL");
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query.trim().toLowerCase());

  const filtered = reports.filter((report) => {
    if (level !== "ALL" && report.riskLevel !== level) return false;
    if (!deferredQuery) return true;
    return [report.displayName, report.username, report.summary, report.content]
      .some((field) => field?.toLowerCase().includes(deferredQuery));
  });

  const filters = [{ key: "ALL", label: "全部", count: reports.length }, ...riskDefs.map((def) => ({
    key: def.key, label: def.label, count: reports.filter((item) => item.riskLevel === def.key).length,
  }))];

  return (
    <div className={styles.viewBody}>
      <div className={styles.toolbar}>
        <div className={styles.chips} role="tablist" aria-label="按风险筛选">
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
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索学生或摘要" />
        </label>
      </div>

      {filtered.length ? (
        <div className={styles.table} role="table" aria-label="咨询报告">
          <div className={styles.tableHead} role="row">
            <span role="columnheader">学生</span>
            <span role="columnheader">摘要</span>
            <span role="columnheader">情绪 / 意图</span>
            <span role="columnheader">置信</span>
            <span role="columnheader">风险</span>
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
                <strong>{report.displayName || report.username || "未知学生"}</strong>
                <small className="mono">#{report.id} · {shortTime(report.createdAt)}</small>
              </span>
              <span role="cell" className={styles.cellSummary}>{report.summary || report.content}</span>
              <span role="cell" className={styles.cellTags}>
                <span>{emotion(report.emotion).label}</span>
                <span>{intent(report.intent).label}</span>
              </span>
              <span role="cell" className="mono">{Math.round((report.confidence || 0) * 100)}%</span>
              <span role="cell"><Pip def={risk(report.riskLevel)} /></span>
            </button>
          ))}
        </div>
      ) : (
        <p className={styles.quiet}>{reports.length ? "没有符合条件的报告。" : "还没有咨询报告。"}</p>
      )}
    </div>
  );
}
