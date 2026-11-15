"use client";

import { ArrowRightOutlined } from "@ant-design/icons";
import { Button, Form, Input } from "antd";
import { Aura } from "@/components/aura";
import { AuraOrb } from "@/components/aura-orb";
import { BrandMark } from "@/components/brand-mark";
import { BrushStroke } from "@/components/brush-stroke";
import { StatusDot } from "@/components/status-dot";
import { LanguageToggle } from "@/components/language-toggle";
import { useI18n } from "@/lib/i18n";
import { useServiceHealth } from "@/lib/session";
import { isLocalDemo, useSignIn, type SignInValues } from "./use-sign-in";
import styles from "./login.module.css";

const demoAccount: SignInValues = { username: "student", password: "student123" };

/** Student entrance. Staff use a separate entrance that this page never links to. */
export function LoginView() {
  const t = useI18n();
  const service = useServiceHealth();
  const { submitting, feedback, signIn, continueAsGuest } = useSignIn("student");

  return (
    <div className={styles.page}>
      <Aura className={styles.aura} />
      <div className={styles.fade} aria-hidden="true" />

      <header className={styles.nav}>
        <BrandMark size={28} withWordmark />
        <div className={styles.navRight}>
          <StatusDot {...service} />
          <LanguageToggle />
        </div>
      </header>

      <main className={styles.hero}>
        <section>
          <p className={styles.kicker}>{t.login.kicker}</p>
          <h1 className={styles.title}>
            <span className={styles.line}>{t.login.line1}</span>
            <span className={styles.line}>
              {t.login.line2Before}
              <span className={styles.highlight}>
                {t.login.highlight}
                <BrushStroke className={styles.stroke} delay={0.9} />
              </span>
              {t.login.line2After}
            </span>
          </h1>
          <p className={styles.lede}>{t.login.lede}</p>
        </section>

        <section className={styles.card} aria-labelledby="signin-title">
          <div className={styles.cardHead}>
            <AuraOrb size={44} state="idle" />
            <div>
              <h2 id="signin-title">{t.login.cardTitle}</h2>
              <p>{t.login.cardNote}</p>
            </div>
          </div>

          <Form<SignInValues>
            layout="vertical"
            size="large"
            initialValues={isLocalDemo ? demoAccount : undefined}
            onFinish={signIn}
            requiredMark={false}
            className={styles.form}
          >
            <Form.Item label={t.login.username} name="username" rules={[{ required: true, message: t.login.usernameRequired }]}>
              <Input autoComplete="username" />
            </Form.Item>
            <Form.Item label={t.login.password} name="password" rules={[{ required: true, message: t.login.passwordRequired }]}>
              <Input.Password autoComplete="current-password" />
            </Form.Item>
            <Button className={styles.submit} type="primary" htmlType="submit" block loading={submitting} iconPlacement="end" icon={<ArrowRightOutlined />}>
              {t.login.submit}
            </Button>
          </Form>

          <div className={styles.or} aria-hidden="true"><span>{t.login.or}</span></div>
          <Button className={styles.guest} size="large" block disabled={submitting} onClick={continueAsGuest}>
            {t.login.guest}
          </Button>
          <p className={styles.guestNote}>{t.login.guestNote}</p>

          <p className={styles.feedback} data-tone={feedback.tone} aria-live="polite">{feedback.text}</p>
          <p className={styles.crisis}>{t.login.crisis((text) => <strong>{text}</strong>)}</p>
        </section>
      </main>

      <footer className={styles.foot}>
        <ol className={styles.principles}>
          {t.login.principles.map(([title, note], index) => (
            <li key={index} style={{ animationDelay: `${0.5 + index * 0.12}s` }}>
              <span className="mono">0{index + 1}</span>
              <strong>{title}</strong>
              <small>{note}</small>
            </li>
          ))}
        </ol>
        <p className={styles.notice}>{t.notice.clinical} {t.notice.portfolio}</p>
      </footer>
    </div>
  );
}
