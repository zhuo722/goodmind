"use client";

import { useEffect, useState } from "react";
import { CloseOutlined } from "@ant-design/icons";
import { Aura } from "@/components/aura";
import { AuraOrb } from "@/components/aura-orb";
import { useI18n } from "@/lib/i18n";
import styles from "./breathing.module.css";

const phases = [
  { key: "in", seconds: 4 },
  { key: "hold", seconds: 4 },
  { key: "out", seconds: 6 },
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
  const t = useI18n();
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
    <div className={styles.layer} role="dialog" aria-modal="true" aria-label={t.breathing.dialog}>
      <Aura className={styles.aura} energy={phase.key === "in" ? 0.6 : 0} />
      <button type="button" className={styles.close} onClick={onClose} aria-label={t.breathing.end}>
        <CloseOutlined />
      </button>
      <div className={styles.stage}>
        <div className={styles.ring} style={{ animationDuration: `${cycleSeconds}s` }} />
        <div className={styles.orb} style={{ animationDuration: `${cycleSeconds}s` }}>
          <AuraOrb size={260} state="still" />
        </div>
        <div className={styles.caption} aria-live="polite">
          <strong>{t.breathing[phase.key]}</strong>
          <span className="mono">{phase.remaining}</span>
        </div>
      </div>
      <p className={styles.note}>
        {rounds >= 4 ? t.breathing.done : t.breathing.guide}
      </p>
      <p className={`${styles.count} mono`}>{t.breathing.round(rounds + 1)}</p>
    </div>
  );
}
