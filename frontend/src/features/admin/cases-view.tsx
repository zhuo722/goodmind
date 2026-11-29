import type { RiskCase } from "@/types/api";
import { Pip } from "./charts";
import { useI18n } from "@/lib/i18n";
import { toneColor, useLabels } from "./labels";
import styles from "./admin.module.css";

interface CasesViewProps {
  cases: RiskCase[];
  onOpen: (item: RiskCase) => void;
}

/** Board grouped by follow-up status; unknown statuses get their own trailing column. */
export function CasesView({ cases, onOpen }: CasesViewProps) {
  const t = useI18n();
  const L = useLabels();
  const known = new Set(L.caseStatusDefs.map((def) => def.key));
  const extra = [...new Set(cases.map((item) => item.status).filter((status) => !known.has(status)))];
  const columns = [...L.caseStatusDefs, ...extra.map((status) => L.caseStatus(status))];

  if (!cases.length) return <p className={styles.quiet}>{t.admin.cases.none}</p>;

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
                  <span className="mono">{t.admin.cases.caseNo(item.id)}</span>
                  <Pip def={L.risk(item.riskLevel)} />
                </span>
                <span className={styles.caseSummary}>{item.summary}</span>
                <span className={styles.caseFoot}>
                  <span>{item.followedUpBy || t.admin.cases.notFollowed}</span>
                  <span className="mono">{L.relativeTime(item.updatedAt)}</span>
                </span>
              </button>
            )) : <p className={styles.columnEmpty}>{t.admin.cases.empty}</p>}
          </section>
        );
      })}
    </div>
  );
}
