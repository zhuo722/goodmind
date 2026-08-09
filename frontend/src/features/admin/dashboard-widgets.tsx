import {
  AlertOutlined,
  BarChartOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  FileExcelOutlined,
  FileSearchOutlined,
  FolderOpenOutlined,
  RightOutlined,
  SafetyCertificateOutlined,
} from "@ant-design/icons";
import { Badge, Button, Card, Col, Empty, Progress, Row, Space, Statistic, Tabs, Tag, Typography } from "antd";
import type { ReactNode } from "react";
import { buildSevenDayTrend, countBy, percentage } from "@/lib/dashboard";
import type { Report, RiskCase, ToolRecord } from "@/types/api";

export interface DashboardData {
  reports: Report[];
  cases: RiskCase[];
  excel: ToolRecord[];
  alerts: ToolRecord[];
}

interface DistributionItem {
  key: string;
  label: string;
  color: string;
}

const riskDefinitions: DistributionItem[] = [
  { key: "LOW", label: "低风险", color: "#398070" },
  { key: "MEDIUM", label: "中风险", color: "#c18a3e" },
  { key: "HIGH", label: "高风险", color: "#a7475c" },
];
const emotionDefinitions: DistributionItem[] = [
  { key: "NORMAL", label: "平稳", color: "#398070" },
  { key: "ANXIETY", label: "焦虑", color: "#c18a3e" },
  { key: "DEPRESSED", label: "低落", color: "#9b6b80" },
  { key: "HIGH_RISK", label: "高风险", color: "#a7475c" },
];
const intentDefinitions: DistributionItem[] = [
  { key: "CHAT", label: "日常交流", color: "#4d73a0" },
  { key: "CONSULT", label: "心理咨询", color: "#8a6ea8" },
  { key: "RISK", label: "风险干预", color: "#a7475c" },
];

export function displayTime(value?: string): string {
  return value ? new Date(value).toLocaleString("zh-CN") : "";
}

function statusLabel(status?: string): string {
  const labels: Record<string, string> = {
    SUCCESS: "成功", FAILED: "失败", OPEN: "待跟进", ALERT_SENT: "已预警", ACKNOWLEDGED: "已确认",
  };
  return labels[(status || "").toUpperCase()] || status || "未知";
}

function statusColor(status?: string): string {
  const value = (status || "").toUpperCase();
  if (value === "SUCCESS" || value === "ACKNOWLEDGED") return "success";
  if (value === "FAILED" || value === "ALERT_SENT") return "error";
  return "warning";
}

function riskColor(risk?: string): string {
  if (risk === "HIGH") return "error";
  if (risk === "MEDIUM") return "warning";
  return "success";
}

export function roleLabel(role?: string): string {
  const labels: Record<string, string> = { USER: "学生", ASSISTANT: "MindBridge", SYSTEM: "系统" };
  return labels[(role || "").toUpperCase()] || role || "未知角色";
}

export function Metrics({ data }: { data: DashboardData }) {
  const high = data.reports.filter((item) => item.riskLevel === "HIGH").length;
  const open = data.cases.filter((item) => item.status === "OPEN").length;
  const values = [
    { label: "咨询报告", value: data.reports.length, meta: "累计沉淀", icon: <FileSearchOutlined />, tone: "blue" },
    { label: "高风险报告", value: high, meta: `占比 ${percentage(high, data.reports.length)}%`, icon: <SafetyCertificateOutlined />, tone: "red" },
    { label: "待跟进个案", value: open, meta: `共 ${data.cases.length} 个个案`, icon: <ClockCircleOutlined />, tone: "amber" },
    { label: "台账写入", value: data.excel.length, meta: `成功 ${data.excel.filter((item) => item.status === "SUCCESS").length}`, icon: <FileExcelOutlined />, tone: "teal" },
    { label: "风险预警", value: data.alerts.length, meta: `成功 ${data.alerts.filter((item) => item.status === "SUCCESS").length}`, icon: <AlertOutlined />, tone: "purple" },
  ];
  return (
    <Row gutter={[14, 14]} className="metric-grid">
      {values.map((item) => (
        <Col flex="1 1 190px" key={item.label}>
          <Card className={`metric-card metric-${item.tone}`} variant="borderless">
            <div className="metric-icon">{item.icon}</div>
            <Statistic title={item.label} value={item.value} />
            <Typography.Text type="secondary">{item.meta}</Typography.Text>
          </Card>
        </Col>
      ))}
    </Row>
  );
}

function Distribution({ definitions, counts }: { definitions: DistributionItem[]; counts: Record<string, number> }) {
  const total = definitions.reduce((sum, item) => sum + (counts[item.key] || 0), 0);
  return <div className="distribution-list">{definitions.map((item) => {
    const count = counts[item.key] || 0;
    return <div className="distribution-row" key={item.key}>
      <span>{item.label}</span>
      <Progress percent={percentage(count, total)} showInfo={false} strokeColor={item.color} size="small" />
      <strong>{count}</strong>
    </div>;
  })}</div>;
}

function Insight({ title, label, children }: { title: string; label: string; children: ReactNode }) {
  return <Card className="insight-card" size="small" variant="borderless" title={<div><span className="section-kicker">{label}</span><strong>{title}</strong></div>}>{children}</Card>;
}

export function Analytics({ data, updatedAt }: { data: DashboardData; updatedAt: string }) {
  const trend = buildSevenDayTrend(data.reports);
  const max = Math.max(1, ...trend.map((item) => item.count));
  const toolCounts = {
    EXCEL_SUCCESS: data.excel.filter((item) => item.status === "SUCCESS").length,
    EXCEL_FAILED: data.excel.filter((item) => item.status === "FAILED").length,
    ALERT_SUCCESS: data.alerts.filter((item) => item.status === "SUCCESS").length,
    ALERT_FAILED: data.alerts.filter((item) => item.status === "FAILED").length,
  };
  return <Card className="analytics-card" variant="borderless" title={<div><span className="section-kicker">DATA INSIGHTS</span><strong>咨询与风险数据洞察</strong></div>} extra={<Tag icon={<CheckCircleOutlined />} color="success">{updatedAt}</Tag>}>
    <Row gutter={[14, 14]}>
      <Col xs={24} xl={9}>
        <Card className="trend-card" size="small" title={<Space><BarChartOutlined />近 7 日报告趋势</Space>} extra={<Typography.Text type="secondary">共 {trend.reduce((sum, item) => sum + item.count, 0)} 条</Typography.Text>}>
          <div className="trend-bars">
            {trend.map((item) => {
              const label = new Intl.DateTimeFormat("zh-CN", { month: "numeric", day: "numeric" }).format(item.date);
              return <div className="trend-bar" title={`${label}：${item.count} 条报告`} key={item.key}><strong>{item.count}</strong><div><span style={{ height: `${item.count ? Math.max(10, (item.count / max) * 100) : 3}%` }} /></div><small>{label}</small></div>;
            })}
          </div>
        </Card>
      </Col>
      <Col xs={24} xl={15}>
        <div className="insight-grid">
          <Insight title="风险等级" label="RISK"><Distribution definitions={riskDefinitions} counts={countBy(data.reports, "riskLevel")} /></Insight>
          <Insight title="情绪分布" label="EMOTION"><Distribution definitions={emotionDefinitions} counts={countBy(data.reports, "emotion")} /></Insight>
          <Insight title="意图类型" label="INTENT"><Distribution definitions={intentDefinitions} counts={countBy(data.reports, "intent")} /></Insight>
          <Insight title="工具状态" label="DELIVERY"><Distribution definitions={[
            { key: "EXCEL_SUCCESS", label: "台账成功", color: "#398070" },
            { key: "EXCEL_FAILED", label: "台账失败", color: "#a7475c" },
            { key: "ALERT_SUCCESS", label: "预警成功", color: "#4d73a0" },
            { key: "ALERT_FAILED", label: "预警失败", color: "#a7475c" },
          ]} counts={toolCounts} /></Insight>
        </div>
      </Col>
    </Row>
  </Card>;
}

function EmptyRecords({ text }: { text: string }) {
  return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={text} />;
}

function ToolRecords({ records, kind }: { records: ToolRecord[]; kind: "excel" | "alert" }) {
  if (!records.length) return <EmptyRecords text={kind === "excel" ? "暂无 Excel 写入记录" : "暂无预警发送记录"} />;
  return <div className="tool-record-list">{records.slice(0, 8).map((item) => <article className="tool-record" key={`${kind}-${item.id}`}>
    <div className="record-icon">{kind === "excel" ? <FileExcelOutlined /> : <AlertOutlined />}</div>
    <div>
      <Space wrap><strong>报告 #{item.reportId}</strong><Tag color={statusColor(item.status)}>{statusLabel(item.status)}</Tag></Space>
      <Typography.Text type="secondary">{kind === "excel" ? `${displayTime(item.createdAt)}${item.filePath ? ` · ${item.filePath}` : ""}` : `${item.channel || "通知"} · ${item.recipient || "未配置接收人"} · ${displayTime(item.createdAt)}`}</Typography.Text>
      <p>{item.message || "无附加信息"}</p>
    </div>
  </article>)}</div>;
}

export function AdminRecords({ data, activeSession, onSelectReport }: { data: DashboardData; activeSession: string | null; onSelectReport: (sessionId: string) => void }) {
  const reports = data.reports.length ? <div className="report-list">{data.reports.map((item) =>
    <Button key={item.id} type="text" className={`report-row${activeSession === item.sessionId ? " active" : ""}`} onClick={() => onSelectReport(item.sessionId)}>
      <div className="report-main"><Space wrap><strong>{item.displayName || item.username || "未知学生"}</strong><Tag color={riskColor(item.riskLevel)}>{item.riskLevel}</Tag><Tag>{item.emotion || "NORMAL"}</Tag></Space><Typography.Paragraph ellipsis={{ rows: 2 }}>{item.summary}</Typography.Paragraph><Typography.Text type="secondary">{item.intent || "CHAT"} · {displayTime(item.createdAt)}</Typography.Text></div>
      <RightOutlined />
    </Button>
  )}</div> : <EmptyRecords text="暂无咨询报告" />;

  const cases = data.cases.length ? <div className="case-list">{data.cases.map((item) =>
    <Card key={item.id} size="small" className="case-card" title={<Space><SafetyCertificateOutlined /><strong>个案 #{item.id}</strong></Space>} extra={<Tag color={statusColor(item.status)}>{statusLabel(item.status)}</Tag>}>
      <Space wrap><Tag color={riskColor(item.riskLevel)}>{item.riskLevel}</Tag><Typography.Text type="secondary">负责人：{item.owner || "未分配"}</Typography.Text></Space>
      <Typography.Paragraph ellipsis={{ rows: 3 }}>{item.summary}</Typography.Paragraph>
      <Typography.Text type="secondary">更新于 {displayTime(item.updatedAt)}</Typography.Text>
    </Card>
  )}</div> : <EmptyRecords text="暂无风险个案" />;

  const deliveries = <div className="delivery-grid"><Card size="small" title={<Space><FileExcelOutlined />Excel 写入</Space>} extra={<Badge count={data.excel.length} showZero />}><ToolRecords records={data.excel} kind="excel" /></Card><Card size="small" title={<Space><AlertOutlined />风险预警</Space>} extra={<Badge count={data.alerts.length} showZero />}><ToolRecords records={data.alerts} kind="alert" /></Card></div>;

  return <Card className="records-card" variant="borderless" title={<div><span className="section-kicker">OPERATIONS</span><strong>风险运营与咨询记录</strong></div>}>
    <Tabs items={[
      { key: "reports", label: <Space><FileSearchOutlined />咨询报告 <Badge count={data.reports.length} showZero /></Space>, children: reports },
      { key: "cases", label: <Space><FolderOpenOutlined />风险个案 <Badge count={data.cases.length} showZero /></Space>, children: cases },
      { key: "delivery", label: <Space><FileExcelOutlined />工具执行</Space>, children: deliveries },
    ]} />
  </Card>;
}
