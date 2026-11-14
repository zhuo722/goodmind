import type { RiskCase } from "@/types/api";
import { Pip } from "./charts";
import { caseStatus, caseStatusDefs, relativeTime, risk, toneColor } from "./labels";
import styles from "./admin.module.css";

interface CasesViewProps {
  cases: RiskCase[];
  onOpen: (item: RiskCase) => void;
}

/** Board grouped by follow-up status; unknown statuses get their own trailing column. */
export function CasesView({ cases, onOpen }: CasesViewProps) {
  const known = new Set(caseStatusDefs.map((def) => def.key));
  const extra = [...new Set(cases.map((item) => item.status).filter((status) => !known.has(status)))];
  const columns = [...caseStatusDefs, ...extra.map((status) => caseStatus(status))];

  if (!cases.length) return <p className={styles.quiet}>还没有风险个案。高风险对话会自动在这里建档。</p>;

  return (
    <div className={styles.board}>
      {columns.map((column) => {
        const items = cases.filter((item) => item.status === column.key);
        return (
          <section key={column.key} className={styles.column} aria-label={column.label}>
            <header>
              <i style={{ background: toneColor[column.tone] }} />
              <h2>{column.label}</h2>
              <span className="mono">{items.length}</span>
            </header>
            {items.length ? items.map((item) => (
              <button key={item.id} type="button" className={styles.caseCard} onClick={() => onOpen(item)}>
                <span className={styles.caseTop}>
                  <span className="mono">个案 #{item.id}</span>
                  <Pip def={risk(item.riskLevel)} />
                </span>
                <span className={styles.caseSummary}>{item.summary}</span>
                <span className={styles.caseFoot}>
                  <span>{item.owner || "未分配"}</span>
                  <span className="mono">{relativeTime(item.updatedAt)}</span>
                </span>
              </button>
            )) : <p className={styles.columnEmpty}>暂无</p>}
          </section>
        );
      })}
    </div>
  );
}
