import type { Health, Message, Settings, StreamEvent } from "../types";

function url(apiBase: string, path: string): string {
  return `${apiBase.replace(/\/+$/, "")}${path}`;
}

export async function fetchHealth(apiBase: string, signal?: AbortSignal): Promise<Health> {
  const res = await fetch(url(apiBase, "/api/health"), { signal });
  if (!res.ok) throw new Error(`Health check failed (${res.status})`);
  return res.json();
}

/** POST /api/chat and parse the Server-Sent Events stream. */
export async function streamChat(
  settings: Settings,
  messages: Pick<Message, "role" | "content">[],
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch(url(settings.apiBase, "/api/chat"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      messages,
      options: {
        use_rag: settings.useRag,
        use_adapter: settings.useAdapter,
        temperature: settings.temperature,
        max_new_tokens: settings.maxNewTokens,
      },
    }),
    signal,
  });
  if (!res.ok || !res.body) {
    const detail = await res.text().catch(() => "");
    throw new Error(`Server error ${res.status}${detail ? `: ${detail.slice(0, 200)}` : ""}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      const raw = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      for (const line of raw.split("\n")) {
        if (line.startsWith("data: ")) onEvent(JSON.parse(line.slice(6)) as StreamEvent);
      }
    }
  }
}
