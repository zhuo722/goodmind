"use client";

import type { ReactNode } from "react";
import { App, ConfigProvider, theme } from "antd";
import zhCN from "antd/locale/zh_CN";

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm: theme.defaultAlgorithm,
        cssVar: {},
        token: {
          colorPrimary: "#246b63",
          colorInfo: "#356ca5",
          colorSuccess: "#2f7d68",
          colorWarning: "#b77936",
          colorError: "#a7475c",
          colorText: "#18312e",
          colorTextSecondary: "#687b77",
          colorBgLayout: "#f3f7f5",
          borderRadius: 12,
          borderRadiusLG: 18,
          controlHeight: 42,
        },
        components: {
          Card: { headerFontSize: 17 },
          Input: { activeShadow: "0 0 0 3px rgba(36, 107, 99, 0.12)" },
        },
      }}
    >
      <App>{children}</App>
    </ConfigProvider>
  );
}
