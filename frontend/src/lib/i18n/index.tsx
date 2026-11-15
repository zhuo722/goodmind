"use client";

import { createContext, useContext, useEffect, useSyncExternalStore, type ReactNode } from "react";
import { en, type Messages } from "./en";
import { zh } from "./zh";

export type Locale = "en" | "zh";
export type { Messages };

const STORAGE_KEY = "goodmind.locale";
const CHANGE_EVENT = "goodmind:locale";
const dictionaries: Record<Locale, Messages> = { en, zh };

/** Fallback for browsers where storage throws (private mode, blocked site data). */
let memoryLocale: Locale | null = null;

function readLocale(): Locale {
  if (memoryLocale) return memoryLocale;
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "zh" ? "zh" : "en";
  } catch {
    return "en";
  }
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function setLocale(locale: Locale): void {
  memoryLocale = locale;
  try {
    window.localStorage.setItem(STORAGE_KEY, locale);
  } catch {
    // keep the in-memory choice for this tab
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

const I18nContext = createContext<Messages>(en);

/** English is the default; the server always renders English and the client switches after hydration. */
export function I18nProvider({ children }: { children: ReactNode }) {
  const locale = useSyncExternalStore(subscribe, readLocale, (): Locale => "en");

  useEffect(() => {
    document.documentElement.lang = locale === "zh" ? "zh-CN" : "en";
  }, [locale]);

  return <I18nContext.Provider value={dictionaries[locale]}>{children}</I18nContext.Provider>;
}

export function useI18n(): Messages {
  return useContext(I18nContext);
}
