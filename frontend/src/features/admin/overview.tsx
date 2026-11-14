import { ArrowRightOutlined } from "@ant-design/icons";
import { buildSevenDayTrend, countBy, localDateKey, percentage } from "@/lib/dashboard";
import type { Report } from "@/types/api";
import { Pip, SplitBar, TrendColumns, type StackedDay } from "./charts";
import { emotionDefs, intentDefs, risk, riskDefs, relativeTime } from "./labels";
import type { DashboardData } from "./use-admin-data";
import styles from "./admin.module.css";

interface OverviewProps {
  data: DashboardData;
  onOpenReport: (report: Report) => void;
  onNavigate: (view: "reports" | "cases") => void;
}

function headline(data: DashboardData) {
  const openHigh = data.cases.filter((item) => item.status === "OPEN" && item.riskLevel === "HIGH").length;
  const open = data.cases.filter((item) => item.status === "OPEN").length;
  if (openHigh) return <>有 <em>{openHigh}</em> 位同学的高风险信号<br />还在等待跟进。</>;
  if (open) return <>{open} 个个案待跟进，<br />暂无未处理的高风险信号。</>;
  if (data.reports.length) return <>一切平稳。<br />所有个案均已有人跟进。</>;
  return <>还没有咨询报告。<br />学生开始对话后，这里会亮起来。</>;
}

export function Overview({ data, onOpenReport, onNavigate }: OverviewProps) {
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
    { label: "咨询报告", value: data.reports.length, meta: `今日 +${todayCount}` },
    { label: "高风险报告", value: highCount, meta: `占 ${percentage(highCount, data.reports.length)}%`, alert: highCount > 0 },
    { label: "待跟进个案", value: openCount, meta: `共 ${data.cases.length} 个`, alert: openCount > 0 },
    { label: "台账写入", value: data.excel.length, meta: `成功 ${excelOk}` },
    { label: "风险预警", value: data.alerts.length, meta: `送达 ${alertOk}` },
  ];

  return (
    <div className={styles.overview}>
      <h1 className={styles.headline}>{headline(data)}</h1>

      <dl className={styles.metrics}>
        {metrics.map((metric) => (
          <div key={metric.label} data-alert={metric.alert || undefined}>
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
            <h2>近七日报告</h2>
            <span className="mono">{weekTotal} 条 · <i className={styles.emberKey} /> 高风险</span>
          </header>
          <TrendColumns days={trend} />
        </section>

        <section className={styles.panel}>
          <header className={styles.panelHead}><h2>风险构成</h2></header>
          <SplitBar defs={riskDefs} counts={countBy(data.reports, "riskLevel")} />
          <header className={styles.panelHead}><h2>情绪</h2></header>
          <SplitBar defs={emotionDefs} counts={countBy(data.reports, "emotion")} />
          <header className={styles.panelHead}><h2>意图</h2></header>
          <SplitBar defs={intentDefs} counts={countBy(data.reports, "intent")} />
        </section>
      </div>

      <section className={styles.panel}>
        <header className={styles.panelHead}>
          <h2>需要留意</h2>
          <button type="button" className={styles.textLink} onClick={() => onNavigate("reports")}>
            全部报告 <ArrowRightOutlined />
          </button>
        </header>
        {attention.length ? (
          <ul className={styles.attention}>
            {attention.map((report) => (
              <li key={report.id}>
                <button type="button" onClick={() => onOpenReport(report)} data-risk={report.riskLevel}>
                  <span className={styles.attentionWho}>
                    <strong>{report.displayName || report.username}</strong>
                    <small className="mono">{relativeTime(report.createdAt)}</small>
                  </span>
                  <span className={styles.attentionSummary}>{report.summary || report.content}</span>
                  <Pip def={risk(report.riskLevel)} />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className={styles.quiet}>没有中高风险报告。保持关注就好。</p>
        )}
      </section>
    </div>
  );
}
