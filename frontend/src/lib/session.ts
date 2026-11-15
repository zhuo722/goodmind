"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { StatusState } from "@/components/status-dot";
import { apiJson, displayModel, isAdmin, logout } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { AgentStatus, HealthStatus, Profile } from "@/types/api";

/** Health is stored as a status code, so the label follows the current language. */
type Health = { kind: "pending" } | { kind: "up" } | { kind: "offline" } | { kind: "other"; status: string };

async function readServiceHealth(): Promise<Health> {
  try {
    const response = await fetch("/actuator/health");
    const health = (await response.json()) as HealthStatus;
    return health.status === "UP" ? { kind: "up" } : { kind: "other", status: health.status };
  } catch {
    return { kind: "offline" };
  }
}

export function useServiceHealth(): StatusState {
  const t = useI18n();
  const [health, setHealth] = useState<Health>({ kind: "pending" });
  useEffect(() => {
    let alive = true;
    void readServiceHealth().then((state) => {
      if (alive) setHealth(state);
    });
    return () => {
      alive = false;
    };
  }, []);
  if (health.kind === "up") return { text: t.status.serviceOnline, tone: "ok" };
  if (health.kind === "offline") return { text: t.status.serviceOffline, tone: "down" };
  if (health.kind === "other") return { text: t.status.service(health.status), tone: "down" };
  return { text: t.status.connecting, tone: "pending" };
}

type ModelState = { kind: "pending" } | { kind: "real"; label: string } | { kind: "mock" } | { kind: "unknown" };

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
  const t = useI18n();
  const [model, setModel] = useState<ModelState>({ kind: "pending" });

  useEffect(() => {
    const signInPath = role === "admin" ? "/admin/login" : "/";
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
            ? { kind: "real", label: `${status.provider} · ${displayModel(status.model)}` }
            : { kind: "mock" });
        }).catch(() => {
          if (alive) setModel({ kind: "unknown" });
        });
      })
      .catch(() => {
        // 401: no session or it expired / was revoked.
        if (alive) router.replace(signInPath);
      });
    return () => {
      alive = false;
    };
  }, [role, router]);

  const modelStatus: StatusState =
    model.kind === "real" ? { text: model.label, tone: "ok" }
      : model.kind === "mock" ? { text: t.status.mockModel, tone: "pending" }
        : model.kind === "unknown" ? { text: t.status.modelUnknown, tone: "down" }
          : { text: t.status.loadingModel, tone: "pending" };
  return { profile, model: modelStatus };
}

/** Each audience signs out back to its own entrance. */
export function useLogout(signInPath: "/" | "/admin/login" = "/"): () => void {
  const router = useRouter();
  return () => {
    void logout().finally(() => router.push(signInPath));
  };
}
