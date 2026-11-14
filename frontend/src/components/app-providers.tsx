"use client";

import type { ReactNode } from "react";
import { App, ConfigProvider, theme } from "antd";
import zhCN from "antd/locale/zh_CN";

const ink = "#1c2321";
const forest = "#2f4a3f";
const fontSans = '"Instrument Sans Variable", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

/**
 * Ant Design stays the primitive layer (forms, drawers, uploads, toasts),
 * but every token is pulled toward the paper-and-ink system so nothing reads as stock antd.
 */
export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm: theme.defaultAlgorithm,
        cssVar: {},
        token: {
          colorPrimary: forest,
          colorInfo: "#5e7c8c",
          colorSuccess: "#6e8b6b",
          colorWarning: "#b8862f",
          colorError: "#c2502e",
          colorText: ink,
          colorTextSecondary: "#4a524e",
          colorTextTertiary: "#858a82",
          colorTextQuaternary: "#a9aca4",
          colorBorder: "rgba(28, 35, 33, 0.18)",
          colorBorderSecondary: "rgba(28, 35, 33, 0.1)",
          colorBgLayout: "#f3eee4",
          colorBgContainer: "#fbf8f2",
          colorBgElevated: "#fbf8f2",
          colorFillTertiary: "rgba(28, 35, 33, 0.05)",
          fontFamily: fontSans,
          fontSize: 15,
          borderRadius: 10,
          borderRadiusLG: 16,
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
            activeShadow: "0 0 0 3px rgba(47, 74, 63, 0.12)",
            hoverBorderColor: "rgba(28, 35, 33, 0.32)",
          },
          Drawer: {
            colorBgElevated: "#f3eee4",
          },
          Message: {
            contentBg: ink,
            colorText: "#f3eee4",
          },
        },
      }}
    >
      <App>{children}</App>
    </ConfigProvider>
  );
}
