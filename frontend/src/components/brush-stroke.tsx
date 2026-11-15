import { useId } from "react";
import styles from "./brush-stroke.module.css";

interface BrushStrokeProps {
  className?: string;
  /** Delay before the stroke paints itself in, in seconds. */
  delay?: number;
}

/**
 * Iridescent dry-brush swoosh. The path paints itself in via stroke-dashoffset;
 * a turbulence displacement roughens the edges and a streak mask leaves bristle gaps.
 */
export function BrushStroke({ className, delay = 0.4 }: BrushStrokeProps) {
  const id = useId().replace(/:/g, "");
  return (
    <svg className={`${styles.stroke} ${className ?? ""}`} viewBox="0 0 600 40" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id={`g${id}`} x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#b49ae6" />
          <stop offset="0.3" stopColor="#ee8fb0" />
          <stop offset="0.55" stopColor="#f4ae7e" />
          <stop offset="0.75" stopColor="#efcb6a" />
          <stop offset="1" stopColor="#84cfb9" />
        </linearGradient>
        <filter id={`f${id}`} x="-5%" y="-60%" width="110%" height="220%">
          <feTurbulence type="fractalNoise" baseFrequency="0.02 0.6" numOctaves="2" seed="3" result="noise" />
          <feDisplacementMap in="SourceGraphic" in2="noise" scale="5" xChannelSelector="R" yChannelSelector="G" result="rough" />
          <feTurbulence type="fractalNoise" baseFrequency="0.004 0.9" numOctaves="1" seed="11" result="bristles" />
          <feColorMatrix in="bristles" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1.1 0.35" result="mask" />
          <feComposite in="rough" in2="mask" operator="in" />
        </filter>
      </defs>
      <path
        className={styles.path}
        style={{ animationDelay: `${delay}s` }}
        d="M10 27 C 120 15, 230 11, 330 15 S 520 27, 590 12"
        pathLength={1}
        stroke={`url(#g${id})`}
        filter={`url(#f${id})`}
      />
    </svg>
  );
}
