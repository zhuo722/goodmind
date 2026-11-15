import styles from "./aura-orb.module.css";

export type OrbState = "still" | "idle" | "thinking" | "speaking";

interface AuraOrbProps {
  size?: number;
  state?: OrbState;
  className?: string;
}

/**
 * GoodMind's presence: an iridescent orb whose rhythm follows the conversation —
 * slow breathing while idle, a quicker pulse while thinking, a shimmer while replying.
 */
export function AuraOrb({ size = 40, state = "idle", className }: AuraOrbProps) {
  return (
    <span
      className={`${styles.orb} ${className ?? ""}`}
      data-state={state}
      style={{ ["--size" as string]: `${size}px` }}
      aria-hidden="true"
    >
      <span className={styles.halo} />
      <span className={styles.body} />
      <span className={styles.gloss} />
    </span>
  );
}
