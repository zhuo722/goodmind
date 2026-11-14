"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { StatusState } from "@/components/status-dot";
import { apiJson, clearAuth, displayModel, isAdmin, readAuth } from "@/lib/api";
import type { AgentStatus, HealthStatus, Profile } from "@/types/api";

export async function readServiceHealth(): Promise<StatusState> {
  try {
    const response = await fetch("/actuator/health");
    const health = (await response.json()) as HealthStatus;
    return health.status === "UP"
      ? { text: "服务在线", tone: "ok" }
      : { text: `服务 ${health.status}`, tone: "down" };
  } catch {
    return { text: "服务离线", tone: "down" };
  }
}

export function useServiceHealth(): StatusState {
  const [service, setService] = useState<StatusState>({ text: "连接中", tone: "pending" });
  useEffect(() => {
    let alive = true;
    void readServiceHealth().then((state) => {
      if (alive) setService(state);
    });
    return () => {
      alive = false;
    };
  }, []);
  return service;
}

export interface RoleSession {
  profile: Profile | null;
  model: StatusState;
}

/**
 * Guards a role-specific workspace: redirects anonymous users to login
 * and users of the other role to their own workspace.
 */
export function useRoleSession(role: "student" | "admin"): RoleSession {
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [model, setModel] = useState<StatusState>({ text: "读取模型", tone: "pending" });

  useEffect(() => {
    if (!readAuth()?.token) {
      router.replace("/");
      return;
    }
    let alive = true;
    void apiJson<Profile>("/api/profile")
      .then((current) => {
        if (!alive) return;
        const admin = isAdmin(current);
        if (role === "admin" && !admin) return router.replace("/student");
        if (role === "student" && admin) return router.replace("/admin");
        setProfile(current);
        return apiJson<AgentStatus>("/api/agent/status").then((status) => {
          if (!alive) return;
          setModel(status.realModelEnabled
            ? { text: `${status.provider} · ${displayModel(status.model)}`, tone: "ok" }
            : { text: "Mock 演示模型", tone: "pending" });
        }).catch(() => {
          if (alive) setModel({ text: "模型状态未知", tone: "down" });
        });
      })
      .catch(() => {
        clearAuth();
        router.replace("/");
      });
    return () => {
      alive = false;
    };
  }, [role, router]);

  return { profile, model };
}

export function useLogout(): () => void {
  const router = useRouter();
  return () => {
    clearAuth();
    router.push("/");
  };
}
