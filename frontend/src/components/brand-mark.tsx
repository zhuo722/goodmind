import { useId } from "react";

interface BrandMarkProps {
  size?: number;
  tone?: "ink" | "paper";
  withWordmark?: boolean;
}

/** An iridescent arch between two anchors: one person on each side of the bridge. */
export function BrandMark({ size = 28, tone = "ink", withWordmark = false }: BrandMarkProps) {
  const id = useId().replace(/:/g, "");
  const anchor = tone === "ink" ? "var(--ink)" : "var(--paper-raised)";
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 10, color: anchor }}>
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
        <defs>
          <linearGradient id={`arch${id}`} x1="0" x2="1" y1="0" y2="0">
            <stop offset="0" stopColor="#c7b7ea" />
            <stop offset="0.45" stopColor="#f2a9c0" />
            <stop offset="1" stopColor="#f7c6a0" />
          </linearGradient>
        </defs>
        <path d="M6 22a10 10 0 0 1 20 0" fill="none" stroke={`url(#arch${id})`} strokeWidth="3" strokeLinecap="round" />
        <circle cx="6" cy="22" r="2.6" fill={anchor} />
        <circle cx="26" cy="22" r="2.6" fill={anchor} />
      </svg>
      {withWordmark ? (
        <span style={{ fontFamily: "var(--font-display)", fontSize: size * 0.8, lineHeight: 1, letterSpacing: "-0.01em" }}>
          GoodMind
        </span>
      ) : null}
    </span>
  );
}
