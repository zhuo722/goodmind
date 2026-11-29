"use client";

import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import {
  ApartmentOutlined,
  BookOutlined,
  FileTextOutlined,
  FolderOpenOutlined,
  LogoutOutlined,
  ReloadOutlined,
  SendOutlined,
  SunOutlined,
} from "@ant-design/icons";
import { BrandMark } from "@/components/brand-mark";
import { LanguageToggle } from "@/components/language-toggle";
import { StatusDot } from "@/components/status-dot";
import { useI18n } from "@/lib/i18n";
import { useLogout, useRoleSession, useServiceHealth } from "@/lib/session";
import type { Report, RiskCase } from "@/types/api";
import { CasesView } from "./cases-view";
import { DeliveryView } from "./delivery-view";
import { DetailDrawer, type Detail } from "./detail-drawer";
import { KnowledgePanel } from "./knowledge-panel";
import { Overview } from "./overview";
import { ReportsView } from "./reports-view";
import { TracesView } from "./traces-view";
import { useAdminData } from "./use-admin-data";
import styles from "./admin.module.css";

type View = "overview" | "reports" | "cases" | "traces" | "delivery" | "knowledge";

const views: { key: View; icon: ReactNode }[] = [
  { key: "overview", icon: <SunOutlined /> },
  { key: "reports", icon: <FileTextOutlined /> },
  { key: "cases", icon: <FolderOpenOutlined /> },
  { key: "traces", icon: <ApartmentOutlined /> },
  { key: "delivery", icon: <SendOutlined /> },
  { key: "knowledge", icon: <BookOutlined /> },
];

const subscribeHash = (callback: () => void) => {
  window.addEventListener("hashchange", callback);
  return () => window.removeEventListener("hashchange", callback);
};
const readHash = () => window.location.hash.slice(1);

function useHashView(): [View, (view: View) => void] {
  const hash = useSyncExternalStore(subscribeHash, readHash, () => "");
  const view = views.some((item) => item.key === hash) ? (hash as View) : "overview";
  return [view, (next) => {
    window.location.hash = next === "overview" ? "" : next;
  }];
}


export function AdminView() {
  const { profile, model } = useRoleSession("admin");
  const service = useServiceHealth();
  const logout = useLogout("/admin/login");
  const admin = useAdminData(profile !== null);
  const [view, setView] = useHashView();
  const [detail, setDetail] = useState<Detail | null>(null);
  const t = useI18n();
  const today = useSyncExternalStore(
    subscribeHash,
    () => new Intl.DateTimeFormat(t.dateLocale, { weekday: "long", day: "numeric", month: "long" }).format(new Date()),
    () => "",
  );
  const { traces, loadTraces } = admin;

  useEffect(() => {
    if (view === "traces" && profile && traces === null) void loadTraces();
  }, [view, profile, traces, loadTraces]);

  const openCount = admin.data.cases.filter((item) => item.status === "OPEN").length;
  const highCount = admin.data.reports.filter((item) => item.riskLevel === "HIGH").length;
  const counts: Partial<Record<View, { value: number; alert?: boolean }>> = {
    reports: { value: admin.data.reports.length, alert: highCount > 0 },
    cases: { value: openCount, alert: openCount > 0 },
  };
  const name = profile?.displayName || profile?.username || t.admin.staffFallback;

  function refreshAll() {
    void Promise.all([admin.refresh(), admin.refreshKnowledge(), traces !== null ? loadTraces() : null]);
  }

  const openReport = (report: Report) => setDetail({ kind: "report", report });
  const openCase = (item: RiskCase) => setDetail({ kind: "case", item });

  return (
    <div className={styles.shell}>
      <nav className={styles.nav} aria-label={t.admin.workspace}>
        <div className={styles.navBrand}>
          <BrandMark size={24} tone="paper" withWordmark />
          <span className="mono">Care Team</span>
        </div>
        <ul className={styles.navList}>
          {views.map((item) => (
            <li key={item.key}>
              <button
                type="button"
                aria-current={view === item.key ? "page" : undefined}
                onClick={() => setView(item.key)}
              >
                {item.icon}
                <span>{t.admin.nav[item.key]}</span>
                {counts[item.key]?.value ? (
                  <em className="mono" data-alert={counts[item.key]?.alert || undefined}>{counts[item.key]?.value}</em>
                ) : null}
              </button>
            </li>
          ))}
        </ul>
        <div className={styles.navFoot}>
          <StatusDot {...service} />
          <StatusDot {...model} />
          <LanguageToggle tone="dark" className={styles.language} />
          <div className={styles.navAccount}>
            <span className={styles.navAvatar} aria-hidden="true">{name.slice(0, 1).toUpperCase()}</span>
            <strong>{name}</strong>
            <button type="button" onClick={logout} aria-label={t.common.signOut} title={t.common.signOut}><LogoutOutlined /></button>
          </div>
        </div>
      </nav>

      <main className={styles.main}>
        <header className={styles.mainHead}>
          <div>
            <p className="mono">{today || " "}</p>
            {view !== "overview" ? <h1>{t.admin.titles[view]}</h1> : null}
          </div>
          <button type="button" className={styles.refresh} onClick={refreshAll} disabled={admin.refreshing}>
            <ReloadOutlined spin={admin.refreshing} />
            <span className="mono">
              {admin.error ? t.admin.refreshFailed : admin.updatedAt
                ? t.admin.updated(admin.updatedAt.toLocaleTimeString(t.dateLocale, { hour: "2-digit", minute: "2-digit" }))
                : t.common.loading}
            </span>
          </button>
        </header>

        {admin.error ? <p className={styles.errorBanner}>{t.admin.loadFailed(admin.error)}</p> : null}

        {!admin.loaded ? (
          <div className={styles.skeleton} aria-busy="true" aria-label={t.common.loading}>
            <span /><span /><span />
          </div>
        ) : (
          <div className={styles.viewEnter} key={view}>
            {view === "overview" ? <Overview data={admin.data} onOpenReport={openReport} onNavigate={setView} /> : null}
            {view === "reports" ? (
              <ReportsView reports={admin.data.reports} activeId={detail?.kind === "report" ? detail.report.id : null} onOpen={openReport} />
            ) : null}
            {view === "cases" ? <CasesView cases={admin.data.cases} onOpen={openCase} /> : null}
            {view === "traces" ? <TracesView traces={admin.traces} error={admin.tracesError} /> : null}
            {view === "delivery" ? <DeliveryView excel={admin.data.excel} /> : null}
            {view === "knowledge" ? (
              <KnowledgePanel status={admin.knowledge} statusError={admin.knowledgeError} onRefresh={admin.refreshKnowledge} />
            ) : null}
          </div>
        )}
      </main>

      <DetailDrawer
        detail={detail}
        reports={admin.data.reports}
        onClose={() => setDetail(null)}
        onOpenReport={openReport}
        onCaseUpdated={(item) => {
          admin.updateCase(item);
          setDetail({ kind: "case", item });
        }}
      />
    </div>
  );
}
