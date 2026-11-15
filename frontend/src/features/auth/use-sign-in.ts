"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, apiJson, isAdmin, login, startGuest, type Audience } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Profile } from "@/types/api";

export type { Audience };
export type SignInValues = { username: string; password: string };
export type Feedback = { text: string; tone: "idle" | "ok" | "error" };
type FeedbackKey = "idle" | "demo" | "checking" | "studentOnly" | "noWorkspace" | "welcome" | "wrong" | "tooMany";

/** Demo passwords exist only in local development; production seeds its own. */
export const isLocalDemo = process.env.NODE_ENV === "development";
type FeedbackState = { key: FeedbackKey } | { key: "error"; message: string | null };

const home = (profile: Profile) => (isAdmin(profile) ? "/admin" : "/student");

/**
 * Shared sign-in flow for the two separate entrances.
 * The backend enforces the audience before issuing a session, so a staff account
 * can never end up signed in through the student page (and vice versa).
 */
export function useSignIn(audience: Audience) {
  const t = useI18n();
  const router = useRouter();
  const [submitting, setSubmitting] = useState(false);
  const [state, setState] = useState<FeedbackState>({ key: isLocalDemo ? "demo" : "idle" });

  // Already signed in (valid session cookie) on the matching entrance → go straight in.
  useEffect(() => {
    let alive = true;
    apiJson<Profile>("/api/profile")
      .then((profile) => {
        if (alive && isAdmin(profile) === (audience === "staff")) router.replace(home(profile));
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [audience, router]);

  async function signIn(values: SignInValues) {
    setSubmitting(true);
    setState({ key: "checking" });
    try {
      const profile = await login(values.username.trim(), values.password, audience);
      setState({ key: "welcome" });
      router.push(home(profile));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) setState({ key: "wrong" });
      else if (error instanceof ApiError && error.status === 403) setState({ key: audience === "student" ? "studentOnly" : "noWorkspace" });
      else if (error instanceof ApiError && error.status === 429) setState({ key: "tooMany" });
      else setState({ key: "error", message: error instanceof Error ? error.message : null });
    } finally {
      setSubmitting(false);
    }
  }

  async function continueAsGuest() {
    setSubmitting(true);
    setState({ key: "checking" });
    try {
      await startGuest();
      setState({ key: "welcome" });
      router.push("/student");
    } catch (error) {
      if (error instanceof ApiError && error.status === 429) setState({ key: "tooMany" });
      else setState({ key: "error", message: error instanceof Error ? error.message : null });
    } finally {
      setSubmitting(false);
    }
  }

  // Feedback is stored as a key so it re-renders in the current language.
  const messages: Record<FeedbackKey, Feedback> = {
    idle: { text: "", tone: "idle" },
    demo: { text: t.signIn.demoFilled, tone: "idle" },
    checking: { text: t.signIn.checking, tone: "idle" },
    welcome: { text: t.signIn.welcome, tone: "ok" },
    studentOnly: { text: t.signIn.studentOnly, tone: "error" },
    noWorkspace: { text: t.signIn.noWorkspace, tone: "error" },
    wrong: { text: t.signIn.wrong, tone: "error" },
    tooMany: { text: t.signIn.tooMany, tone: "error" },
  };
  const feedback: Feedback = state.key === "error"
    ? { text: state.message || t.signIn.wrong, tone: "error" }
    : messages[state.key];

  return { submitting, feedback, signIn, continueAsGuest };
}
