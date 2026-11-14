export interface Starter {
  title: string;
  note: string;
  text: string;
}

export const starters: Starter[] = [
  { title: "最近睡不好", note: "躺下后脑子停不下来", text: "我最近压力很大，晚上总是睡不着。" },
  { title: "考试前很慌", note: "心里乱，怎么都静不下来", text: "我感觉很焦虑，考试前完全静不下来。" },
  { title: "有点孤单", note: "没力气，也不太想说话", text: "我最近情绪很低落，不太想和别人说话。" },
  { title: "和家里起了矛盾", note: "家人、朋友或亲密关系", text: "我想聊聊最近和家人的矛盾。" },
];

export type WeatherKey = "clear" | "partly" | "overcast" | "drizzle" | "storm";

export interface Weather {
  key: WeatherKey;
  label: string;
  line: string;
}

/** Mood as weather: easier to name than an emotion, and it never asks for a score. */
export const weathers: Weather[] = [
  { key: "clear", label: "晴", line: "今天心里挺晴朗的，想和你分享一点事。" },
  { key: "partly", label: "多云", line: "今天心情像多云，有好有坏，说不太清楚。" },
  { key: "overcast", label: "阴", line: "今天心里有点阴沉沉的，提不起劲。" },
  { key: "drizzle", label: "小雨", line: "今天心里下着小雨，有点难过。" },
  { key: "storm", label: "雷雨", line: "今天心里像雷雨天，情绪很乱、很难受。" },
];

export interface Helpline {
  name: string;
  number: string;
  tel: string;
  note: string;
}

/**
 * Singapore / NTU resources. NTU's after-hours line differs across NTU pages,
 * so only the office-hours UCC number is listed; confirm with UCC before adding more.
 */
export const helplines: Helpline[] = [
  { name: "national mindline", number: "1771", tel: "1771", note: "24 小时 · WhatsApp 6669 1771" },
  { name: "SOS 撒玛利亚会", number: "1767", tel: "1767", note: "24 小时 · 有轻生念头时" },
  { name: "NTU 心理咨询中心 UCC", number: "6790 4462", tel: "+6567904462", note: "工作日办公时间" },
  { name: "紧急救护", number: "995", tel: "995", note: "有人身危险时" },
];

export function greetingForHour(hour: number): string {
  if (hour < 0) return "你好";
  if (hour < 5) return "夜深了";
  if (hour < 11) return "早上好";
  if (hour < 14) return "中午好";
  if (hour < 18) return "下午好";
  return "晚上好";
}
