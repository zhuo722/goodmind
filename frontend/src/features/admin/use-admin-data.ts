"use client";

import { useCallback, useEffect, useState } from "react";
import { apiJson } from "@/lib/api";
import type { AgentTrace, KnowledgeStatus, Report, RiskCase, ToolRecord } from "@/types/api";

export interface DashboardData {
  reports: Report[];
  cases: RiskCase[];
  excel: ToolRecord[];
  alerts: ToolRecord[];
}

export interface AdminData {
  data: DashboardData;
  loaded: boolean;
  refreshing: boolean;
  updatedAt: Date | null;
  error: string;
  knowledge: KnowledgeStatus | null;
  knowledgeError: string;
  traces: AgentTrace[] | null;
  tracesError: string;
  refresh: () => Promise<void>;
  refreshKnowledge: () => Promise<void>;
  loadTraces: () => Promise<void>;
}

const empty: DashboardData = { reports: [], cases: [], excel: [], alerts: [] };

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Unknown error";
}

export function useAdminData(enabled: boolean): AdminData {
  const [data, setData] = useState<DashboardData>(empty);
  const [loaded, setLoaded] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [error, setError] = useState("");
  const [knowledge, setKnowledge] = useState<KnowledgeStatus | null>(null);
  const [knowledgeError, setKnowledgeError] = useState("");
  const [traces, setTraces] = useState<AgentTrace[] | null>(null);
  const [tracesError, setTracesError] = useState("");

  const refreshKnowledge = useCallback(() => apiJson<KnowledgeStatus>("/api/admin/knowledge/status")
    .then((status) => {
      setKnowledge(status);
      setKnowledgeError("");
    })
    .catch((reason: unknown) => setKnowledgeError(message(reason))), []);

  const loadTraces = useCallback(() => apiJson<AgentTrace[]>("/api/admin/agent-traces")
    .then((items) => {
      setTraces(items);
      setTracesError("");
    })
    .catch((reason: unknown) => setTracesError(message(reason))), []);

  // Only sets state after awaiting, so it is safe to call from an effect.
  const fetchDashboard = useCallback(() => Promise.all([
    apiJson<Report[]>("/api/admin/reports"),
    apiJson<RiskCase[]>("/api/admin/cases"),
    apiJson<ToolRecord[]>("/api/admin/excel-records"),
    apiJson<ToolRecord[]>("/api/admin/alerts"),
  ])
    .then(([reports, cases, excel, alerts]) => {
      setData({ reports, cases, excel, alerts });
      setUpdatedAt(new Date());
      setError("");
    })
    .catch((reason: unknown) => setError(message(reason)))
    .finally(() => {
      setLoaded(true);
      setRefreshing(false);
    }), []);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    await fetchDashboard();
  }, [fetchDashboard]);

  useEffect(() => {
    if (!enabled) return;
    void Promise.all([fetchDashboard(), refreshKnowledge()]);
  }, [enabled, fetchDashboard, refreshKnowledge]);

  return {
    data, loaded, refreshing, updatedAt, error,
    knowledge, knowledgeError, traces, tracesError,
    refresh, refreshKnowledge, loadTraces,
  };
}
