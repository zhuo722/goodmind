"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRightOutlined,
  HeartOutlined,
  LockOutlined,
  SafetyCertificateOutlined,
  TeamOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Alert, Avatar, Button, Card, Form, Input, Space, Tag, Typography } from "antd";
import { StatusPill, type PillTone } from "@/components/status-pill";
import { apiJson, clearAuth, encodeBasicToken, isAdmin, readAuth, saveAuth } from "@/lib/api";
import { useBodyClass } from "@/lib/use-body-class";
import type { HealthStatus, Profile } from "@/types/api";

type PillState = { text: string; tone: PillTone };
type LoginValues = { username: string; password: string };

export default function LoginPage() {
  useBodyClass("login-page");
  const router = useRouter();
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ text: string; type: "info" | "success" | "error" }>({
    text: "可使用下方演示账号快速体验",
    type: "info",
  });
  const [service, setService] = useState<PillState>({ text: "正在连接", tone: "warn" });

  useEffect(() => {
    void fetch("/actuator/health")
      .then((response) => response.json() as Promise<HealthStatus>)
      .then((health) => setService({
        text: health.status === "UP" ? "服务正常" : `服务 ${health.status}`,
        tone: health.status === "UP" ? "ok" : "danger",
      }))
      .catch(() => setService({ text: "服务不可用", tone: "danger" }));

    const auth = readAuth();
    if (!auth?.token) return;
    void apiJson<Profile>("/api/profile", {}, auth.token)
      .then((profile) => {
        saveAuth(auth.token, profile);
        router.replace(isAdmin(profile) ? "/admin" : "/student");
      })
      .catch(clearAuth);
  }, [router]);

  async function login(values: LoginValues) {
    setSubmitting(true);
    setFeedback({ text: "正在验证账号…", type: "info" });
    try {
      const token = encodeBasicToken(values.username.trim(), values.password);
      const profile = await apiJson<Profile>("/api/profile", {}, token);
      saveAuth(token, profile);
      setFeedback({ text: "登录成功，正在进入工作台", type: "success" });
      router.push(isAdmin(profile) ? "/admin" : "/student");
    } catch (error) {
      clearAuth();
      setFeedback({ text: error instanceof Error ? error.message : "账号验证失败", type: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-hero">
        <div className="login-brand">
          <Avatar shape="square" size={58} className="brand-avatar" icon={<HeartOutlined />} />
          <div><span>MINDBRIDGE</span><strong>校园心理智能体</strong></div>
        </div>
        <div className="hero-copy">
          <Tag variant="filled" icon={<SafetyCertificateOutlined />}>安全 · 私密 · 有边界</Tag>
          <Typography.Title>让每一次表达<br />都被认真听见</Typography.Title>
          <Typography.Paragraph>
            面向学生的温和心理陪伴，以及面向辅导员的风险洞察与个案协作平台。
          </Typography.Paragraph>
        </div>
        <div className="hero-features">
          <div><HeartOutlined /><span><strong>即时陪伴</strong><small>流式回应此刻感受</small></span></div>
          <div><LockOutlined /><span><strong>隐私优先</strong><small>对话边界清晰可控</small></span></div>
          <div><TeamOutlined /><span><strong>专业衔接</strong><small>必要时建议现实支持</small></span></div>
        </div>
      </section>

      <section className="login-side">
        <div className="login-status"><StatusPill {...service} /><span>MindBridge Agent Service</span></div>
        <Card className="login-card" variant="borderless">
          <div className="login-card-head">
            <span className="section-kicker">ACCOUNT GATE</span>
            <Typography.Title level={2}>欢迎回来</Typography.Title>
            <Typography.Text type="secondary">登录后自动进入对应角色工作台</Typography.Text>
          </div>
          <Form<LoginValues>
            layout="vertical"
            size="large"
            initialValues={{ username: "student", password: "student123" }}
            onFinish={login}
            requiredMark={false}
          >
            <Form.Item label="用户名" name="username" rules={[{ required: true, message: "请输入用户名" }]}>
              <Input prefix={<UserOutlined />} placeholder="请输入用户名" autoComplete="username" />
            </Form.Item>
            <Form.Item label="密码" name="password" rules={[{ required: true, message: "请输入密码" }]}>
              <Input.Password prefix={<LockOutlined />} placeholder="请输入密码" autoComplete="current-password" />
            </Form.Item>
            <Button type="primary" htmlType="submit" block loading={submitting} iconPlacement="end" icon={<ArrowRightOutlined />}>
              进入工作台
            </Button>
          </Form>
          <Alert className="login-feedback" showIcon type={feedback.type} title={feedback.text} />
          <div className="demo-accounts">
            <span>演示账号</span>
            <Space wrap><Tag>学生 student / student123</Tag><Tag>管理员 admin / admin123</Tag></Space>
          </div>
        </Card>
        <p className="login-disclaimer">心理支持不替代专业诊断；如遇紧急危险，请立即联系当地紧急服务。</p>
      </section>
    </main>
  );
}
