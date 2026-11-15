"use client";

import type { ReactNode } from "react";
import { App, ConfigProvider, theme } from "antd";
import enGB from "antd/locale/en_GB";
import zhCN from "antd/locale/zh_CN";
import { I18nProvider, useI18n } from "@/lib/i18n";

const ink = "#2a2421";
const fontSans = '"Instrument Sans Variable", "Noto Sans SC Variable", "PingFang SC", "Microsoft YaHei", sans-serif';

/**
 * Ant Design stays the primitive layer (forms, drawers, uploads, toasts),
 * but every token is pulled toward the paper-and-ink system so nothing reads as stock antd.
 */
export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <I18nProvider>
      <ThemedApp>{children}</ThemedApp>
    </I18nProvider>
  );
}

function ThemedApp({ children }: { children: ReactNode }) {
  const t = useI18n();
  return (
    <ConfigProvider
      locale={t.locale === "zh" ? zhCN : enGB}
      theme={{
        algorithm: theme.defaultAlgorithm,
        cssVar: {},
        token: {
          colorPrimary: ink,
          colorInfo: "#7ea4b4",
          colorSuccess: "#7a9a86",
          colorWarning: "#c69142",
          colorError: "#d0603f",
          colorText: ink,
          colorTextSecondary: "#5c534d",
          colorTextTertiary: "#978c84",
          colorTextQuaternary: "#a9aca4",
          colorBorder: "rgba(42, 36, 33, 0.16)",
          colorBorderSecondary: "rgba(42, 36, 33, 0.08)",
          colorBgLayout: "#f3ebe1",
          colorBgContainer: "#fcf8f3",
          colorBgElevated: "#fcf8f3",
          colorFillTertiary: "rgba(28, 35, 33, 0.05)",
          fontFamily: fontSans,
          fontSize: 15,
          borderRadius: 12,
          borderRadiusLG: 20,
          borderRadiusSM: 6,
          controlHeight: 44,
          controlHeightLG: 50,
          boxShadow: "0 1px 0 rgba(28,35,33,.04), 0 12px 32px -12px rgba(28,35,33,.18)",
          boxShadowSecondary: "0 1px 0 rgba(28,35,33,.04), 0 18px 40px -16px rgba(28,35,33,.24)",
          motionEaseOut: "cubic-bezier(0.22, 1, 0.36, 1)",
        },
        components: {
          Button: {
            primaryShadow: "none",
            defaultShadow: "none",
            fontWeight: 500,
          },
          Input: {
            activeShadow: "0 0 0 3px rgba(199, 183, 234, 0.35)",
            hoverBorderColor: "rgba(42, 36, 33, 0.3)",
          },
          Drawer: {
            colorBgElevated: "#f3ebe1",
          },
          Message: {
            contentBg: ink,
            colorText: "#f3ebe1",
          },
        },
      }}
    >
      <App>{children}</App>
    </ConfigProvider>
  );
}
