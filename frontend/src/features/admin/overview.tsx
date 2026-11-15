import { ArrowRightOutlined } from "@ant-design/icons";
import { buildSevenDayTrend, countBy, localDateKey, percentage } from "@/lib/dashboard";
import { useI18n, type Messages } from "@/lib/i18n";
import type { Report } from "@/types/api";
import { Pip, SplitBar, TrendColumns, type StackedDay } from "./charts";
import { useLabels } from "./labels";
import type { DashboardData } from "./use-admin-data";
import styles from "./admin.module.css";

interface OverviewProps {
  data: DashboardData;
  onOpenReport: (report: Report) => void;
  onNavigate: (view: "reports" | "cases") => void;
}

function headline(data: DashboardData, t: Messages) {
  const openHigh = data.cases.filter((item) => item.status === "OPEN" && item.riskLevel === "HIGH").length;
  const open = data.cases.filter((item) => item.status === "OPEN").length;
  if (openHigh) return t.admin.headline.openHigh(openHigh);
  if (open) return t.admin.headline.open(open);
  if (data.reports.length) return t.admin.headline.steady();
  return t.admin.headline.empty();
}

export function Overview({ data, onOpenReport, onNavigate }: OverviewProps) {
  const t = useI18n();
  const L = useLabels();
  const m = t.admin.metrics;
  const highCount = data.reports.filter((item) => item.riskLevel === "HIGH").length;
  const openCount = data.cases.filter((item) => item.status === "OPEN").length;
  const excelOk = data.excel.filter((item) => item.status === "SUCCESS").length;
  const alertOk = data.alerts.filter((item) => item.status === "SUCCESS").length;
  const todayKey = localDateKey(new Date());
  const todayCount = data.reports.filter((item) => localDateKey(item.createdAt) === todayKey).length;

  const highByDay = countBy(data.reports.filter((item) => item.riskLevel === "HIGH").map((item) => ({ day: localDateKey(item.createdAt) })), "day");
  const trend: StackedDay[] = buildSevenDayTrend(data.reports).map((day) => ({ ...day, high: highByDay[day.key.toUpperCase()] || 0 }));
  const weekTotal = trend.reduce((sum, day) => sum + day.count, 0);

  const attention = data.reports
    .filter((item) => item.riskLevel === "HIGH" || item.riskLevel === "MEDIUM")
    .sort((a, b) => (a.riskLevel === b.riskLevel ? b.createdAt.localeCompare(a.createdAt) : a.riskLevel === "HIGH" ? -1 : 1))
    .slice(0, 6);

  const metrics = [
    { key: "reports", label: m.reports, value: data.reports.length, meta: m.reportsMeta(todayCount) },
    { key: "high", label: m.high, value: highCount, meta: m.highMeta(percentage(highCount, data.reports.length)), alert: highCount > 0 },
    { key: "open", label: m.open, value: openCount, meta: m.openMeta(data.cases.length), alert: openCount > 0 },
    { key: "ledger", label: m.ledger, value: data.excel.length, meta: m.ledgerMeta(excelOk) },
    { key: "alerts", label: m.alerts, value: data.alerts.length, meta: m.alertsMeta(alertOk) },
  ];

  return (
    <div className={styles.overview}>
      <h1 className={styles.headline}>{headline(data, t)}</h1>

      <dl className={styles.metrics}>
        {metrics.map((metric) => (
          <div key={metric.key} data-alert={metric.alert || undefined}>
            <dt>{metric.label}</dt>
            <dd>
              <span className={styles.metricValue}>{metric.value}</span>
              <span className={`${styles.metricMeta} mono`}>{metric.meta}</span>
            </dd>
          </div>
        ))}
      </dl>

      <div className={styles.overviewGrid}>
        <section className={styles.panel}>
          <header className={styles.panelHead}>
            <h2>{t.admin.overview.trend}</h2>
            <span className="mono">{t.admin.overview.trendMeta(weekTotal)} · <i className={styles.emberKey} /> {t.admin.overview.highRisk}</span>
          </header>
          <TrendColumns days={trend} />
        </section>

        <section className={styles.panel}>
          <header className={styles.panelHead}><h2>{t.admin.overview.riskMix}</h2></header>
          <SplitBar defs={L.riskDefs} counts={countBy(data.reports, "riskLevel")} />
          <header className={styles.panelHead}><h2>{t.admin.overview.emotion}</h2></header>
          <SplitBar defs={L.emotionDefs} counts={countBy(data.reports, "emotion")} />
          <header className={styles.panelHead}><h2>{t.admin.overview.intent}</h2></header>
          <SplitBar defs={L.intentDefs} counts={countBy(data.reports, "intent")} />
        </section>
      </div>

      <section className={styles.panel}>
        <header className={styles.panelHead}>
          <h2>{t.admin.overview.attention}</h2>
          <button type="button" className={styles.textLink} onClick={() => onNavigate("reports")}>
            {t.admin.overview.allReports} <ArrowRightOutlined />
          </button>
        </header>
        {attention.length ? (
          <ul className={styles.attention}>
            {attention.map((report) => (
              <li key={report.id}>
                <button type="button" onClick={() => onOpenReport(report)} data-risk={report.riskLevel}>
                  <span className={styles.attentionWho}>
                    <strong>{report.displayName || report.username}</strong>
                    <small className="mono">{L.relativeTime(report.createdAt)}</small>
                  </span>
                  <span className={styles.attentionSummary}>{report.summary || report.content}</span>
                  <Pip def={L.risk(report.riskLevel)} />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className={styles.quiet}>{t.admin.overview.quiet}</p>
        )}
      </section>
    </div>
  );
}
