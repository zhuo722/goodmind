"use client";

import { forwardRef, type KeyboardEvent } from "react";
import { ArrowUpOutlined, LoadingOutlined } from "@ant-design/icons";
import { Input } from "antd";
import type { TextAreaRef } from "antd/es/input/TextArea";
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
      <label htmlFor="composer-input" className="visually-hidden">写下你想说的话</label>
      <Input.TextArea
        id="composer-input"
        ref={ref}
        variant="borderless"
        maxLength={LIMIT}
        autoSize={{ minRows: docked ? 1 : 3, maxRows: 8 }}
        placeholder={docked ? "继续说…" : "慢慢写，不用组织好语言。"}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className={styles.composerBar}>
        <span className={styles.composerHint}>
          {value.length > LIMIT * 0.8 ? <span className="mono">{value.length} / {LIMIT}</span> : "Enter 发送 · Shift + Enter 换行"}
        </span>
        <button type="submit" className={styles.send} disabled={!ready} aria-label="发送">
          {busy ? <LoadingOutlined /> : <ArrowUpOutlined />}
        </button>
      </div>
    </form>
  );
});
