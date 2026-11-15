"use client";

import { forwardRef, type KeyboardEvent } from "react";
import { ArrowUpOutlined, LoadingOutlined } from "@ant-design/icons";
import { Input } from "antd";
import type { TextAreaRef } from "antd/es/input/TextArea";
import { useI18n } from "@/lib/i18n";
import styles from "./student.module.css";

const LIMIT = 1000;

interface ComposerProps {
  value: string;
  busy: boolean;
  docked: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
}

export const Composer = forwardRef<TextAreaRef, ComposerProps>(function Composer(
  { value, busy, docked, onChange, onSubmit },
  ref,
) {
  const t = useI18n();
  const ready = value.trim().length > 0 && !busy;

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Respect Chinese IME composition: Enter there confirms a candidate, it must not send.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (ready) onSubmit();
  }

  return (
    <form
      className={styles.composer}
      data-docked={docked}
      onSubmit={(event) => {
        event.preventDefault();
        if (ready) onSubmit();
      }}
    >
      <label htmlFor="composer-input" className="visually-hidden">{t.student.composerLabel}</label>
      <Input.TextArea
        id="composer-input"
        ref={ref}
        variant="borderless"
        maxLength={LIMIT}
        autoSize={{ minRows: docked ? 1 : 3, maxRows: 8 }}
        placeholder={docked ? t.student.placeholderDocked : t.student.placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className={styles.composerBar}>
        <span className={styles.composerHint}>
          {value.length > LIMIT * 0.8 ? <span className="mono">{value.length} / {LIMIT}</span> : t.student.composerHint}
        </span>
        <button type="submit" className={styles.send} disabled={!ready} aria-label={t.student.send}>
          {busy ? <LoadingOutlined /> : <ArrowUpOutlined />}
        </button>
      </div>
    </form>
  );
});
