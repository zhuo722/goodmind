"use client";

import { useEffect, useState } from "react";
import { CloseOutlined } from "@ant-design/icons";
import styles from "./breathing.module.css";

const phases = [
  { label: "吸气", seconds: 4 },
  { label: "停一下", seconds: 4 },
  { label: "慢慢呼气", seconds: 6 },
] as const;

const cycleSeconds = phases.reduce((sum, phase) => sum + phase.seconds, 0);

function phaseAt(elapsed: number) {
  let t = elapsed % cycleSeconds;
  for (const phase of phases) {
    if (t < phase.seconds) return { ...phase, remaining: phase.seconds - t };
    t -= phase.seconds;
  }
  return { ...phases[0], remaining: phases[0].seconds };
}

/** A 4-4-6 paced breathing overlay. The circle is pure CSS; JS only drives the caption. */
export function Breathing({ onClose }: { onClose: () => void }) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => setElapsed((value) => value + 1), 1000);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("keydown", onKey);
    };
  }, [onClose]);

  const phase = phaseAt(elapsed);
  const rounds = Math.floor(elapsed / cycleSeconds);

  return (
    <div className={styles.layer} role="dialog" aria-modal="true" aria-label="一分钟呼吸练习">
      <button type="button" className={styles.close} onClick={onClose} aria-label="结束练习">
        <CloseOutlined />
      </button>
      <div className={styles.stage}>
        <div className={styles.halo} style={{ animationDuration: `${cycleSeconds}s` }} />
        <div className={styles.orb} style={{ animationDuration: `${cycleSeconds}s` }} />
        <div className={styles.caption} aria-live="polite">
          <strong>{phase.label}</strong>
          <span className="mono">{phase.remaining}</span>
        </div>
      </div>
      <p className={styles.note}>
        {rounds >= 4 ? "做得很好。想停就停，想继续也可以。" : "跟着圆圈的节奏，不用刻意，感觉到空气进出就好。"}
      </p>
      <p className={`${styles.count} mono`}>第 {rounds + 1} 轮 · 4 — 4 — 6</p>
    </div>
  );
}
