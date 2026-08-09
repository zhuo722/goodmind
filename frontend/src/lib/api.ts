import type { Profile, StoredAuth } from "@/types/api";

export const AUTH_KEY = "mindbridge.auth";

function storage(): Storage | null {
  return typeof window === "undefined" ? null : window.sessionStorage;
}

export function encodeBasicToken(username: string, password: string): string {
  const bytes = new TextEncoder().encode(`${username}:${password}`);
  let binary = "";
  bytes.forEach((byte) => {
    binary += String.fromCharCode(byte);
  });
  return window.btoa(binary);
}

export function readAuth(): StoredAuth | null {
  try {
    const raw = storage()?.getItem(AUTH_KEY);
    return raw ? (JSON.parse(raw) as StoredAuth) : null;
  } catch {
    return null;
  }
}

export function saveAuth(token: string, profile: Profile): StoredAuth {
  const auth = {
    token,
    username: profile.username,
    displayName: profile.displayName,
    roles: profile.roles ?? [],
  };
  storage()?.setItem(AUTH_KEY, JSON.stringify(auth));
  return auth;
}

export function clearAuth(): void {
  storage()?.removeItem(AUTH_KEY);
}

async function errorMessage(response: Response): Promise<string> {
  const text = await response.text();
  if (!text) return `${response.status} ${response.statusText}`.trim();
  try {
    const body = JSON.parse(text) as { detail?: string };
    return body.detail ?? text;
  } catch {
    return text;
  }
}

export async function apiFetch(
  path: string,
  options: RequestInit = {},
  token = readAuth()?.token,
): Promise<Response> {
  if (!token) throw new Error("登录状态已失效，请重新登录");
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Basic ${token}`);
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) throw new Error(await errorMessage(response));
  return response;
}

export async function apiJson<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const response = await apiFetch(path, options, token);
  return (await response.json()) as T;
}

export function isAdmin(profile: Pick<Profile, "roles"> | StoredAuth): boolean {
  return profile.roles?.some((role) => role.authority === "ROLE_ADMIN") ?? false;
}

export function displayModel(model?: string): string {
  return model?.includes("mindbridge-qwen2.5-7b-ft") ? "微调 Qwen2.5-7B" : model || "mock";
}

