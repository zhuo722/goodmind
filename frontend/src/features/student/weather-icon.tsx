import type { WeatherKey } from "./content";

const cloud = "M9 19h10a4 4 0 0 0 .4-7.98A6 6 0 0 0 7.8 11.2 4 4 0 0 0 9 19Z";

/** Hand-tuned line icons — stroke only, so they inherit text color. */
export function WeatherIcon({ kind, size = 22 }: { kind: WeatherKey; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {kind === "clear" ? (
        <>
          <circle cx="14" cy="14" r="5" />
          {[0, 45, 90, 135, 180, 225, 270, 315].map((deg) => (
            <path key={deg} d="M14 4.5v2.2" transform={`rotate(${deg} 14 14)`} />
          ))}
        </>
      ) : null}
      {kind === "partly" ? (
        <>
          <path d="M10.5 9.2A4.5 4.5 0 0 1 18.4 7" />
          <path d="M9.5 4v1.6M4.6 9.4h1.6M5.9 5.6l1.1 1.1" />
          <path d={cloud} transform="translate(1 1)" />
        </>
      ) : null}
      {kind === "overcast" ? <path d={cloud} transform="translate(0 -1)" /> : null}
      {kind === "drizzle" ? (
        <>
          <path d={cloud} transform="translate(0 -4)" />
          <path d="M10 19l-1 3M15 19l-1 3M20 19l-1 3" />
        </>
      ) : null}
      {kind === "storm" ? (
        <>
          <path d={cloud} transform="translate(0 -4)" />
          <path d="M15 17l-2.5 4h3.5L13.5 25" />
        </>
      ) : null}
    </svg>
  );
}
