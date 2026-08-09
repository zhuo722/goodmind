import { LogoutOutlined, ReloadOutlined, RobotOutlined, SafetyCertificateOutlined } from "@ant-design/icons";
import { Avatar, Button, Space, Typography } from "antd";
import { StatusPill, type PillTone } from "@/components/status-pill";

interface AppHeaderProps {
  kind: "student" | "admin";
  account: string;
  service: { text: string; tone: PillTone };
  model: { text: string; tone: PillTone };
  onLogout: () => void;
  onRefresh?: () => void;
  refreshing?: boolean;
}

export function AppHeader({
  kind,
  account,
  service,
  model,
  onLogout,
  onRefresh,
  refreshing,
}: AppHeaderProps) {
  const admin = kind === "admin";
  return (
    <header className={`app-header ${admin ? "admin-header" : "student-header"}`}>
      <div className="brand-block">
        <Avatar className="brand-avatar" shape="square" size={52} icon={admin ? <SafetyCertificateOutlined /> : <RobotOutlined />} />
        <div className="brand-copy">
          <Typography.Text className="eyebrow">{admin ? "COUNSELOR ADMIN" : "STUDENT COMPANION"}</Typography.Text>
          <Typography.Title level={3}>{admin ? "MindBridge 管理后台" : "MindBridge 学生心理陪伴"}</Typography.Title>
          <Typography.Text type="secondary" className="header-subtitle">
            {admin ? "校园心理风险监测与咨询数据中心" : "随时倾听，认真回应"}
          </Typography.Text>
        </div>
      </div>
      <Space className="header-actions" size={10} wrap>
        <Space.Compact className="system-status">
          <StatusPill {...service} />
          <StatusPill {...model} />
        </Space.Compact>
        <div className="account-chip"><span>{admin ? "管理员" : "学生"}</span><strong>{account}</strong></div>
        {onRefresh ? (
          <Button icon={<ReloadOutlined spin={refreshing} />} onClick={onRefresh} loading={refreshing}>刷新</Button>
        ) : null}
        <Button icon={<LogoutOutlined />} onClick={onLogout}>退出</Button>
      </Space>
    </header>
  );
}
