"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FileTextOutlined, RobotOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Avatar, Card, Drawer, Empty, Space, Spin, Typography } from "antd";
import { AppHeader } from "@/components/app-header";
import type { PillTone } from "@/components/status-pill";
import { AdminRecords, Analytics, Metrics, displayTime, roleLabel, type DashboardData } from "@/features/admin/dashboard-widgets";
import { KnowledgePanel } from "@/features/admin/knowledge-panel";
import { apiJson, clearAuth, displayModel, isAdmin, readAuth } from "@/lib/api";
import { useBodyClass } from "@/lib/use-body-class";
import type { AgentStatus, Conversation, HealthStatus, KnowledgeStatus, Profile, Report, RiskCase, ToolRecord } from "@/types/api";

type PillState = { text: string; tone: PillTone };

const emptyDashboard: DashboardData = { reports: [], cases: [], excel: [], alerts: [] };

export default function AdminPage() {
  useBodyClass("admin-page");
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [service, setService] = useState<PillState>({ text: "正在连接", tone: "warn" });
  const [model, setModel] = useState<PillState>({ text: "读取模型", tone: "warn" });
  const [dashboard, setDashboard] = useState<DashboardData>(emptyDashboard);
  const [refreshing, setRefreshing] = useState(true);
  const [updatedAt, setUpdatedAt] = useState("等待首次刷新");
  const [knowledge, setKnowledge] = useState<KnowledgeStatus | null>(null);
  const [knowledgeError, setKnowledgeError] = useState("");
  const [activeSession, setActiveSession] = useState<string | null>(null);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [conversationLoading, setConversationLoading] = useState(false);
  const [conversationError, setConversationError] = useState("");

  const loadDashboard = useCallback(async () => {
    setRefreshing(true);
    try {
      const [reports, cases, excel, alerts] = await Promise.all([
        apiJson<Report[]>("/api/admin/reports"),
        apiJson<RiskCase[]>("/api/admin/cases"),
        apiJson<ToolRecord[]>("/api/admin/excel-records"),
        apiJson<ToolRecord[]>("/api/admin/alerts"),
      ]);
      setDashboard({ reports, cases, excel, alerts });
      setUpdatedAt(`更新于 ${new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}`);
    } catch (error) {
      setUpdatedAt(`刷新失败：${error instanceof Error ? error.message : "未知错误"}`);
    } finally {
      setRefreshing(false);
    }
  }, []);

  const loadKnowledge = useCallback(async () => {
    try {
      setKnowledge(await apiJson<KnowledgeStatus>("/api/admin/knowledge/status"));
      setKnowledgeError("");
    } catch (error) {
      setKnowledgeError(error instanceof Error ? error.message : "未知错误");
    }
  }, []);

  useEffect(() => {
    const auth = readAuth();
    if (!auth?.token) {
      router.replace("/");
      return;
    }
    void fetch("/actuator/health")
      .then((response) => response.json() as Promise<HealthStatus>)
      .then((health) => setService({ text: health.status === "UP" ? "服务正常" : `服务 ${health.status}`, tone: health.status === "UP" ? "ok" : "danger" }))
      .catch(() => setService({ text: "服务不可用", tone: "danger" }));

    void apiJson<Profile>("/api/profile")
      .then((currentProfile) => {
        if (!isAdmin(currentProfile)) {
          router.replace("/student");
          return;
        }
        setProfile(currentProfile);
        return Promise.all([apiJson<AgentStatus>("/api/agent/status"), loadDashboard(), loadKnowledge()]);
      })
      .then((result) => {
        const status = result?.[0];
        if (!status) return;
        setModel(status.realModelEnabled
          ? { text: `${status.provider} / ${displayModel(status.model)}`, tone: "ok" }
          : { text: "Mock 演示", tone: "warn" });
      })
      .catch(() => {
        clearAuth();
        router.replace("/");
      });
  }, [loadDashboard, loadKnowledge, router]);

  async function loadConversation(sessionId: string) {
    if (!sessionId) return;
    setActiveSession(sessionId);
    setConversation(null);
    setConversationError("");
    setConversationLoading(true);
    try {
      setConversation(await apiJson<Conversation>(`/api/admin/conversations/${encodeURIComponent(sessionId)}`));
    } catch (error) {
      setConversationError(error instanceof Error ? error.message : "未知错误");
    } finally {
      setConversationLoading(false);
    }
  }

  function closeConversation() {
    setActiveSession(null);
    setConversation(null);
    setConversationError("");
  }

  function logout() {
    clearAuth();
    router.push("/");
  }

  function refreshAll() {
    void Promise.all([loadDashboard(), loadKnowledge()]);
  }

  return <div className="page-frame">
    <AppHeader kind="admin" account={profile?.displayName || profile?.username || "管理员"} service={service} model={model} onLogout={logout} onRefresh={refreshAll} refreshing={refreshing} />
    <main className="admin-shell">
      <div className="page-intro">
        <div><span className="section-kicker">OVERVIEW</span><Typography.Title level={2}>心理风险与咨询数据概览</Typography.Title><Typography.Text type="secondary">集中查看风险信号、个案进展和系统交付状态</Typography.Text></div>
      </div>
      <Spin spinning={refreshing && updatedAt === "等待首次刷新"} description="正在加载管理数据…">
        <Space orientation="vertical" size={16} className="admin-content">
          <Metrics data={dashboard} />
          <Analytics data={dashboard} updatedAt={updatedAt} />
          <div className="admin-workspace">
            <AdminRecords data={dashboard} activeSession={activeSession} onSelectReport={(sessionId) => void loadConversation(sessionId)} />
            <KnowledgePanel status={knowledge} statusError={knowledgeError} onRefresh={loadKnowledge} />
          </div>
        </Space>
      </Spin>
    </main>

    <Drawer
      title={<Space><FileTextOutlined /><span>会话档案</span></Space>}
      size="large"
      open={activeSession !== null}
      onClose={closeConversation}
      destroyOnHidden
      extra={conversation ? <Typography.Text type="secondary">{conversation.messages.length} 条消息</Typography.Text> : null}
    >
      <Spin spinning={conversationLoading} description="正在读取完整会话…">
        {conversationError ? <Alert showIcon type="error" title="无法读取会话" description={conversationError} /> : null}
        {conversation ? <>
          <Card size="small" className="conversation-summary"><span className="section-kicker">SESSION</span><Typography.Title level={4}>{conversation.title || conversation.sessionId}</Typography.Title><Typography.Text type="secondary">会话 ID：{conversation.sessionId}</Typography.Text></Card>
          <div className="conversation-list">
            {conversation.messages.length ? conversation.messages.map((message, index) => {
              const role = message.role.toLowerCase();
              return <article className={`conversation-message ${role}`} key={`${message.createdAt}-${index}`}>
                <Avatar icon={role === "user" ? <UserOutlined /> : <RobotOutlined />} />
                <div><Space><strong>{roleLabel(message.role)}</strong><Typography.Text type="secondary">{displayTime(message.createdAt)}</Typography.Text></Space><div className="conversation-bubble">{message.content}</div></div>
              </article>;
            }) : <Empty description="这个会话还没有消息记录" />}
          </div>
        </> : !conversationLoading && !conversationError ? <Empty description="请选择一条报告查看会话" /> : null}
      </Spin>
    </Drawer>
  </div>;
}
