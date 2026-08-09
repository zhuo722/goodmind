import { CheckCircleFilled, ExclamationCircleFilled, LoadingOutlined } from "@ant-design/icons";
import { Tag } from "antd";

export type PillTone = "ok" | "warn" | "danger";

export function StatusPill({ text, tone = "ok" }: { text: string; tone?: PillTone }) {
  const icon = tone === "ok" ? <CheckCircleFilled /> : tone === "danger" ? <ExclamationCircleFilled /> : <LoadingOutlined />;
  const color = tone === "ok" ? "success" : tone === "danger" ? "error" : "warning";
  return <Tag className="status-tag" color={color} icon={icon}>{text}</Tag>;
}
