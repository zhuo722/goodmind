"use client";

import { setLocale, useI18n, type Locale } from "@/lib/i18n";
import styles from "./language-toggle.module.css";

const options: { locale: Locale; label: string; lang: string }[] = [
  { locale: "en", label: "EN", lang: "en" },
  { locale: "zh", label: "中文", lang: "zh-CN" },
];

export function LanguageToggle({ tone = "light", className }: { tone?: "light" | "dark"; className?: string }) {
  const t = useI18n();
  return (
    <div className={`${styles.toggle} ${className ?? ""}`} data-tone={tone} role="group" aria-label={t.common.language}>
      {options.map((option) => (
        <button
          key={option.locale}
          type="button"
          lang={option.lang}
          aria-pressed={t.locale === option.locale}
          onClick={() => setLocale(option.locale)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
