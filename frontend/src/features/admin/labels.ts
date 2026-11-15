"use client";

import { useMemo } from "react";
import { useI18n, type Messages } from "@/lib/i18n";

export type Tone = "ember" | "ochre" | "moss" | "sky" | "plum" | "ink";

export interface LabelDef {
  key: string;
  label: string;
  tone: Tone;
}

export const toneColor: Record<Tone, string> = {
  ember: "var(--ember)",
  ochre: "var(--ochre)",
  moss: "var(--moss)",
  sky: "var(--sky)",
  plum: "var(--plum)",
  ink: "var(--ink-mute)",
};

const tones = {
  risk: { HIGH: "ember", MEDIUM: "ochre", LOW: "moss" },
  emotion: { NORMAL: "moss", ANXIETY: "ochre", DEPRESSED: "plum", HIGH_RISK: "ember" },
  intent: { CHAT: "sky", CONSULT: "plum", RISK: "ember" },
  caseStatus: { OPEN: "ember", ALERT_SENT: "ochre", ACKNOWLEDGED: "moss" },
  toolStatus: { SUCCESS: "moss", FAILED: "ember", PENDING: "ochre", RUNNING: "sky" },
} satisfies Record<string, Record<string, Tone>>;

type Group = keyof typeof tones;

function buildLabels(t: Messages) {
  const L = t.admin.labels;
  const defs = (group: Group): LabelDef[] =>
    Object.entries(tones[group]).map(([key, tone]) => ({ key, tone, label: (L[group] as Record<string, string>)[key] }));
  const find = (group: Group, key?: string): LabelDef => {
    const normalized = (key || "").toUpperCase();
    return defs(group).find((item) => item.key === normalized) ?? { key: normalized, label: key || L.unknown, tone: "ink" };
  };

  const time = (date: Date) => date.toLocaleTimeString(t.dateLocale, { hour: "2-digit", minute: "2-digit" });
  const shortTime = (value?: string): string => {
    if (!value) return "";
    const date = new Date(value);
    const sameDay = date.toDateString() === new Date().toDateString();
    return sameDay ? time(date) : `${date.toLocaleDateString(t.dateLocale, { month: "short", day: "numeric" })} ${time(date)}`;
  };

  return {
    riskDefs: defs("risk"),
    emotionDefs: defs("emotion"),
    intentDefs: defs("intent"),
    caseStatusDefs: defs("caseStatus"),
    risk: (key?: string) => find("risk", key),
    emotion: (key?: string) => find("emotion", key),
    intent: (key?: string) => find("intent", key),
    caseStatus: (key?: string) => find("caseStatus", key),
    toolStatus: (key?: string) => find("toolStatus", key),
    roleLabel: (role?: string) => L.role[(role || "").toUpperCase()] || role || L.unknown,
    time,
    shortTime,
    fullTime: (value?: string) => (value ? new Date(value).toLocaleString(t.dateLocale, { hour12: false }) : ""),
    relativeTime: (value?: string): string => {
      if (!value) return "";
      const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000);
      if (minutes < 1) return L.justNow;
      if (minutes < 60) return L.minutesAgo(minutes);
      const hours = Math.round(minutes / 60);
      if (hours < 24) return L.hoursAgo(hours);
      const days = Math.round(hours / 24);
      return days < 30 ? L.daysAgo(days) : shortTime(value);
    },
  };
}

export type Labels = ReturnType<typeof buildLabels>;

/** Status labels, tones and time formatting in the current language. */
export function useLabels(): Labels {
  const t = useI18n();
  return useMemo(() => buildLabels(t), [t]);
}
