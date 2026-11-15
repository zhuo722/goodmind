/** Language-neutral content data; all wording lives in the i18n dictionaries. */

export type WeatherKey = "clear" | "partly" | "overcast" | "drizzle" | "storm";

/** Mood as weather: easier to name than an emotion, and it never asks for a score. */
export const weatherKeys: WeatherKey[] = ["clear", "partly", "overcast", "drizzle", "storm"];

export type HelplineKey = "mindline" | "sos" | "ucc" | "emergency";

/**
 * Singapore / NTU resources. NTU's after-hours line differs across NTU pages,
 * so only the office-hours UCC number is listed; confirm with UCC before adding more.
 */
export const helplines: { key: HelplineKey; number: string; tel: string }[] = [
  { key: "mindline", number: "1771", tel: "1771" },
  { key: "sos", number: "1767", tel: "1767" },
  { key: "ucc", number: "6790 4462", tel: "+6567904462" },
  { key: "emergency", number: "995", tel: "995" },
];

/** Only greet by name when it's a real name, not a role label such as the demo "Student". */
export function greetingName(displayName?: string, username?: string): string | null {
  const name = displayName?.trim();
  if (!name || name === username || /^(demo\s+)?student$/i.test(name)) return null;
  return name.split(/\s+/)[0];
}
