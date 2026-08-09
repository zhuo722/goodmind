import type { Report } from "@/types/api";

export interface TrendDay {
  date: Date;
  key: string;
  count: number;
}

export function percentage(value: number, total: number): number {
  return total ? Math.round((value / total) * 100) : 0;
}

export function localDateKey(value: string | Date): string {
  const date = new Date(value);
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export function buildSevenDayTrend(reports: Report[], now = new Date()): TrendDay[] {
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  const days = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(today);
    date.setDate(today.getDate() - (6 - index));
    return { date, key: localDateKey(date), count: 0 };
  });
  const byDate = new Map(days.map((day) => [day.key, day]));
  reports.forEach((report) => {
    const day = byDate.get(localDateKey(report.createdAt));
    if (day) day.count += 1;
  });
  return days;
}

export function countBy<T>(items: T[], key: keyof T): Record<string, number> {
  return items.reduce<Record<string, number>>((counts, item) => {
    const value = String(item[key] || "UNKNOWN").toUpperCase();
    counts[value] = (counts[value] ?? 0) + 1;
    return counts;
  }, {});
}

