"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { ArrowRightOutlined } from "@ant-design/icons";
import { Button, Form, Input } from "antd";
import { BrandMark } from "@/components/brand-mark";
import { StatusDot } from "@/components/status-dot";
import { apiJson, clearAuth, encodeBasicToken, isAdmin, readAuth, saveAuth } from "@/lib/api";
import { useServiceHealth } from "@/lib/session";
import type { Profile } from "@/types/api";
import styles from "./login.module.css";

type LoginValues = { username: string; password: string };
type Role = "student" | "admin";

const demoAccounts: Record<Role, LoginValues> = {
  student: { username: "student", password: "student123" },
  admin: { username: "admin", password: "admin123" },
};

const principles = [
  ["倾听，不评判", "不用把话说完整，从一句最真实的开始。"],
  ["私密，有边界", "对话只用于陪伴与必要的安全关怀。"],
  ["需要时，连接真实的人", "风险信号会被温和地转介给辅导员。"],
];

export function LoginView() {
  const router = useRouter();
  const [form] = Form.useForm<LoginValues>();
  const service = useServiceHealth();
  const [role, setRole] = useState<Role>("student");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ text: string; tone: "idle" | "ok" | "error" }>({
    text: "本地演示环境，已为你填好演示账号。",
    tone: "idle",
  });

  useEffect(() => {
    const auth = readAuth();
    if (!auth?.token) return;
    void apiJson<Profile>("/api/profile", {}, auth.token)
      .then((profile) => {
        saveAuth(auth.token, profile);
        router.replace(isAdmin(profile) ? "/admin" : "/student");
      })
      .catch(clearAuth);
  }, [router]);

  function switchRole(next: Role) {
    setRole(next);
    form.setFieldsValue(demoAccounts[next]);
  }

  async function login(values: LoginValues) {
    setSubmitting(true);
    setFeedback({ text: "正在确认身份…", tone: "idle" });
    try {
      const token = encodeBasicToken(values.username.trim(), values.password);
      const profile = await apiJson<Profile>("/api/profile", {}, token);
      saveAuth(token, profile);
      setFeedback({ text: "欢迎回来，正在进入。", tone: "ok" });
      router.push(isAdmin(profile) ? "/admin" : "/student");
    } catch (error) {
      clearAuth();
      setFeedback({ text: error instanceof Error ? error.message : "账号或密码不正确", tone: "error" });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className={styles.page}>
      <section className={styles.story}>
        <header className={styles.storyHead}>
          <BrandMark size={30} withWordmark />
          <span className="mono">校园心理陪伴</span>
        </header>

        <div className={styles.headline}>
          <p className={styles.kicker}>A quiet place to think out loud</p>
          <h1>
            说出来，
            <br />
            心里就轻<span className={styles.mark}>一点</span>。
          </h1>
          <p className={styles.lede}>
            GoodMind 是一位随时在线的倾听者：陪你把压力、失眠、关系里的结理一理；
            当你需要更多帮助时，它会把你带到真实的人身边。
          </p>
        </div>

        <ol className={styles.principles}>
          {principles.map(([title, note], index) => (
            <li key={title}>
              <span className="mono">0{index + 1}</span>
              <strong>{title}</strong>
              <small>{note}</small>
            </li>
          ))}
        </ol>

        <figure className={styles.arch} aria-hidden="true">
          <Image
            src="/assets/goodmind-campus-companion.png"
            alt=""
            fill
            priority
            sizes="(max-width: 960px) 0px, 360px"
          />
        </figure>
      </section>

      <section className={styles.gate}>
        <div className={styles.gateInner}>
          <div className={styles.roleSwitch} role="radiogroup" aria-label="选择身份">
            {(["student", "admin"] as const).map((item) => (
              <button
                key={item}
                type="button"
                role="radio"
                aria-checked={role === item}
                className={role === item ? styles.roleActive : undefined}
                onClick={() => switchRole(item)}
              >
                {item === "student" ? "我是学生" : "我是辅导员"}
              </button>
            ))}
          </div>

          <h2 className={styles.gateTitle}>{role === "student" ? "今天想聊点什么？" : "进入个案工作台"}</h2>
          <p className={styles.gateNote}>
            {role === "student" ? "登录后直接开始一段对话，没有表格要填。" : "查看风险信号、个案进展与 Agent 运行记录。"}
          </p>

          <Form<LoginValues>
            form={form}
            layout="vertical"
            size="large"
            initialValues={demoAccounts.student}
            onFinish={login}
            requiredMark={false}
            className={styles.form}
          >
            <Form.Item label="用户名" name="username" rules={[{ required: true, message: "请输入用户名" }]}>
              <Input variant="underlined" autoComplete="username" />
            </Form.Item>
            <Form.Item label="密码" name="password" rules={[{ required: true, message: "请输入密码" }]}>
              <Input.Password variant="underlined" autoComplete="current-password" />
            </Form.Item>
            <Button
              className={styles.submit}
              type="primary"
              htmlType="submit"
              block
              loading={submitting}
              iconPlacement="end"
              icon={<ArrowRightOutlined />}
            >
              进入
            </Button>
          </Form>

          <p className={styles.feedback} data-tone={feedback.tone} aria-live="polite">{feedback.text}</p>
        </div>

        <footer className={styles.gateFoot}>
          <StatusDot {...service} />
          <p>GoodMind 不替代专业诊断。如果你正处在危险中，请立即拨打 995，或联系 SOS 1767 / national mindline 1771（均为 24 小时）。</p>
        </footer>
      </section>
    </main>
  );
}
