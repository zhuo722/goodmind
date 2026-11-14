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

export const riskDefs: LabelDef[] = [
  { key: "HIGH", label: "高风险", tone: "ember" },
  { key: "MEDIUM", label: "中风险", tone: "ochre" },
  { key: "LOW", label: "低风险", tone: "moss" },
];

export const emotionDefs: LabelDef[] = [
  { key: "NORMAL", label: "平稳", tone: "moss" },
  { key: "ANXIETY", label: "焦虑", tone: "ochre" },
  { key: "DEPRESSED", label: "低落", tone: "plum" },
  { key: "HIGH_RISK", label: "高危", tone: "ember" },
];

export const intentDefs: LabelDef[] = [
  { key: "CHAT", label: "日常交流", tone: "sky" },
  { key: "CONSULT", label: "心理咨询", tone: "plum" },
  { key: "RISK", label: "风险干预", tone: "ember" },
];

export const caseStatusDefs: LabelDef[] = [
  { key: "OPEN", label: "待跟进", tone: "ember" },
  { key: "ALERT_SENT", label: "已预警", tone: "ochre" },
  { key: "ACKNOWLEDGED", label: "已确认", tone: "moss" },
];

const toolStatusDefs: LabelDef[] = [
  { key: "SUCCESS", label: "成功", tone: "moss" },
  { key: "FAILED", label: "失败", tone: "ember" },
  { key: "PENDING", label: "排队中", tone: "ochre" },
  { key: "RUNNING", label: "执行中", tone: "sky" },
];

function find(defs: LabelDef[], key?: string): LabelDef {
  const normalized = (key || "").toUpperCase();
  return defs.find((item) => item.key === normalized) ?? { key: normalized, label: key || "未知", tone: "ink" };
}

export const risk = (key?: string) => find(riskDefs, key);
export const emotion = (key?: string) => find(emotionDefs, key);
export const intent = (key?: string) => find(intentDefs, key);
export const caseStatus = (key?: string) => find(caseStatusDefs, key);
export const toolStatus = (key?: string) => find(toolStatusDefs, key);

export function roleLabel(role?: string): string {
  const labels: Record<string, string> = { USER: "学生", ASSISTANT: "GoodMind", SYSTEM: "系统" };
  return labels[(role || "").toUpperCase()] || role || "未知";
}

export function shortTime(value?: string): string {
  if (!value) return "";
  const date = new Date(value);
  const now = new Date();
  const sameDay = date.toDateString() === now.toDateString();
  return sameDay
    ? date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" }) +
        " " + date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
}

export function fullTime(value?: string): string {
  return value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "";
}

export function relativeTime(value?: string): string {
  if (!value) return "";
  const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000);
  if (minutes < 1) return "刚刚";
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} 小时前`;
  const days = Math.round(hours / 24);
  return days < 30 ? `${days} 天前` : shortTime(value);
}
