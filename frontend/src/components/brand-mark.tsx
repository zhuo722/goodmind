interface BrandMarkProps {
  size?: number;
  tone?: "ink" | "paper";
  withWordmark?: boolean;
}

/** Arch + two anchors: one person on each side of the bridge. */
export function BrandMark({ size = 28, tone = "ink", withWordmark = false }: BrandMarkProps) {
  const stroke = tone === "ink" ? "var(--forest)" : "var(--paper-raised)";
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 10, color: stroke }}>
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
        <path d="M6 22a10 10 0 0 1 20 0" fill="none" stroke={stroke} strokeWidth="2.6" strokeLinecap="round" />
        <circle cx="6" cy="22" r="2.6" fill={stroke} />
        <circle cx="26" cy="22" r="2.6" fill="var(--ember)" />
      </svg>
      {withWordmark ? (
        <span style={{ fontFamily: "var(--font-display)", fontSize: size * 0.78, lineHeight: 1, letterSpacing: "-0.01em" }}>
          GoodMind
        </span>
      ) : null}
    </span>
  );
}
