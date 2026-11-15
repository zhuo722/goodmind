import type { ChatStreamEvent } from "@/types/api";

export function parseSseChunk(
  buffer: string,
  onEvent: (event: ChatStreamEvent) => void,
): string {
  const normalized = buffer.replaceAll("\r\n", "\n");
  const blocks = normalized.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    const payload = block
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart())
      .join("\n");
    if (payload) onEvent(JSON.parse(payload) as ChatStreamEvent);
  }
  return rest;
}

export async function consumeSse(
  response: Response,
  onEvent: (event: ChatStreamEvent) => void,
): Promise<void> {
  if (!response.body) throw new Error("This browser did not return a streaming response");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    buffer = parseSseChunk(buffer, onEvent);
    if (done) break;
  }
  if (buffer.trim()) parseSseChunk(`${buffer}\n\n`, onEvent);
}

