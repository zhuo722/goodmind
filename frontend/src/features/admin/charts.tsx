import type { TrendDay } from "@/lib/dashboard";
import { percentage } from "@/lib/dashboard";
import { useI18n } from "@/lib/i18n";
import { toneColor, type LabelDef } from "./labels";
import styles from "./admin.module.css";

export interface StackedDay extends TrendDay {
  high: number;
}

/** Seven-day columns; the high-risk share of each day is stacked on top in ember. */
export function TrendColumns({ days }: { days: StackedDay[] }) {
  const t = useI18n();
  const max = Math.max(1, ...days.map((day) => day.count));
  const width = 420;
  const height = 180;
  const gap = 14;
  const barWidth = (width - gap * (days.length - 1)) / days.length;
  const fmt = new Intl.DateTimeFormat(t.dateLocale, { day: "numeric", month: "short" });
  const fmtWeek = new Intl.DateTimeFormat(t.dateLocale, { weekday: "short" });

  return (
    <figure className={styles.trend}>
      <svg viewBox={`0 -22 ${width} ${height + 62}`} role="img" aria-label={t.admin.overview.trendAria}>
        {[0.25, 0.5, 0.75, 1].map((line) => (
          <line key={line} x1="0" x2={width} y1={height - height * line} y2={height - height * line} className={styles.gridLine} />
        ))}
        {days.map((day, index) => {
          const x = index * (barWidth + gap);
          const total = day.count ? Math.max(4, (day.count / max) * height) : 2;
          const high = day.count ? (day.high / day.count) * total : 0;
          const isToday = index === days.length - 1;
          return (
            <g key={day.key}>
              <title>{t.admin.overview.trendTip(fmt.format(day.date), day.count, day.high)}</title>
              <rect x={x} y={height - total} width={barWidth} height={total} rx="3" className={isToday ? styles.barToday : styles.bar} />
              {high ? <rect x={x} y={height - total} width={barWidth} height={high} rx="3" fill="var(--ember)" /> : null}
              {day.count ? (
                <text x={x + barWidth / 2} y={height - total - 8} textAnchor="middle" className={styles.barValue}>{day.count}</text>
              ) : null}
              <text x={x + barWidth / 2} y={height + 20} textAnchor="middle" className={styles.axisLabel}>{fmtWeek.format(day.date)}</text>
              <text x={x + barWidth / 2} y={height + 35} textAnchor="middle" className={styles.axisSub}>{fmt.format(day.date)}</text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

/** One horizontal bar split by category, with an inline legend underneath. */
export function SplitBar({ defs, counts }: { defs: LabelDef[]; counts: Record<string, number> }) {
  const total = defs.reduce((sum, def) => sum + (counts[def.key] || 0), 0);
  return (
    <div className={styles.split}>
      <div className={styles.splitTrack} role="img" aria-label={defs.map((def) => `${def.label} ${counts[def.key] || 0}`).join(", ")}>
        {total ? defs.map((def) => {
          const value = counts[def.key] || 0;
          return value ? <span key={def.key} style={{ flexGrow: value, background: toneColor[def.tone] }} /> : null;
        }) : <span style={{ flexGrow: 1 }} className={styles.splitEmpty} />}
      </div>
      <ul className={styles.legend}>
        {defs.map((def) => (
          <li key={def.key}>
            <i style={{ background: toneColor[def.tone] }} />
            <span>{def.label}</span>
            <strong className="mono">{counts[def.key] || 0}</strong>
            <small className="mono">{percentage(counts[def.key] || 0, total)}%</small>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Pip({ def }: { def: LabelDef }) {
  return (
    <span className={styles.pip} style={{ ["--pip" as string]: toneColor[def.tone] }}>
      {def.label}
    </span>
  );
}
