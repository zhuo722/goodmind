"use client";

import { ArrowRightOutlined } from "@ant-design/icons";
import { Button, Form, Input } from "antd";
import { BrandMark } from "@/components/brand-mark";
import { StatusDot } from "@/components/status-dot";
import { LanguageToggle } from "@/components/language-toggle";
import { useI18n } from "@/lib/i18n";
import { useServiceHealth } from "@/lib/session";
import { isLocalDemo, useSignIn, type SignInValues } from "./use-sign-in";
import styles from "./staff-login.module.css";

const demoAccount: SignInValues = { username: "admin", password: "admin123" };

/** Staff entrance for the NTU care team; reached by direct URL, never linked from the student product. */
export function StaffLoginView() {
  const t = useI18n();
  const service = useServiceHealth();
  const { submitting, feedback, signIn } = useSignIn("staff");

  return (
    <main className={styles.page}>
      <div className={styles.panel}>
        <header className={styles.head}>
          <BrandMark size={26} withWordmark />
          <LanguageToggle />
        </header>

        <h1 className={styles.title}>{t.staff.title}</h1>
        <p className={styles.note}>{t.staff.note}</p>

        <Form<SignInValues>
          layout="vertical"
          initialValues={isLocalDemo ? demoAccount : undefined}
          onFinish={signIn}
          requiredMark={false}
          className={styles.form}
        >
          <Form.Item label={t.staff.account} name="username" rules={[{ required: true, message: t.staff.accountRequired }]}>
            <Input autoComplete="username" />
          </Form.Item>
          <Form.Item label={t.staff.password} name="password" rules={[{ required: true, message: t.staff.passwordRequired }]}>
            <Input.Password autoComplete="current-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={submitting} iconPlacement="end" icon={<ArrowRightOutlined />}>
            {t.staff.submit}
          </Button>
        </Form>

        <p className={styles.feedback} data-tone={feedback.tone} aria-live="polite">{feedback.text}</p>

        <footer className={styles.foot}>
          <StatusDot {...service} />
          <p className={styles.notice}>{t.notice.portfolio}</p>
        </footer>
      </div>
    </main>
  );
}
