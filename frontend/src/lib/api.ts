import type { Profile } from "@/types/api";

/**
 * Authentication lives in an HttpOnly session cookie set by the backend.
 * The browser never stores a password or token that JavaScript can read.
 */

/** Earlier versions kept Basic credentials in sessionStorage; make sure none linger. */
function purgeLegacyCredentials(): void {
  try {
    window.sessionStorage.removeItem("goodmind.auth");
  } catch {
    // storage unavailable — nothing to clean
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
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

export async function apiFetch(path: string, options: RequestInit = {}): Promise<Response> {
  const response = await fetch(path, { ...options, credentials: "same-origin" });
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  return response;
}

export async function apiJson<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await apiFetch(path, options);
  return (await response.json()) as T;
}

export type Audience = "student" | "staff";

export async function login(username: string, password: string, audience: Audience): Promise<Profile> {
  purgeLegacyCredentials();
  return apiJson<Profile>("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password, audience }),
  });
}

/** Start a private, temporary student space without signing in. */
export async function startGuest(): Promise<Profile> {
  purgeLegacyCredentials();
  return apiJson<Profile>("/api/auth/guest", { method: "POST" });
}

export async function logout(): Promise<void> {
  purgeLegacyCredentials();
  try {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
  } catch {
    // signing out locally still proceeds; the session expires server-side
  }
}

export function isAdmin(profile: Pick<Profile, "roles">): boolean {
  return profile.roles?.some((role) => role.authority === "ROLE_ADMIN") ?? false;
}

export function displayModel(model?: string): string {
  return model?.includes("goodmind-qwen2.5-7b-ft") ? "Fine-tuned Qwen2.5-7B" : model || "mock";
}
