import type { Conversation, Settings } from "../types";

const KEYS = {
  conversations: "dhc.conversations",
  settings: "dhc.settings",
  theme: "dhc.theme",
} as const;

export const DEFAULT_SETTINGS: Settings = {
  // Empty = same origin (the API serves the UI). Can point to a Kaggle tunnel URL.
  apiBase: new URLSearchParams(location.search).get("api") ?? "",
  useRag: true,
  useAdapter: true, // adapter v2 + RAG scored best in the evaluation; turn off to compare
  temperature: 0.2,
  maxNewTokens: 1024,
};

function read<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export const loadConversations = (): Conversation[] => read(KEYS.conversations, []);

export const saveConversations = (conversations: Conversation[]): void => {
  // Never persist half-streamed messages.
  const clean = conversations.map((c) => ({
    ...c,
    messages: c.messages.map(({ streaming: _streaming, ...m }) => m),
  }));
  localStorage.setItem(KEYS.conversations, JSON.stringify(clean));
};

export const loadSettings = (): Settings => {
  const saved = read<Partial<Settings>>(KEYS.settings, {});
  const fromUrl = new URLSearchParams(location.search).get("api");
  return { ...DEFAULT_SETTINGS, ...saved, ...(fromUrl ? { apiBase: fromUrl } : {}) };
};

export const saveSettings = (settings: Settings): void =>
  localStorage.setItem(KEYS.settings, JSON.stringify(settings));

export type Theme = "light" | "dark";

export const currentTheme = (): Theme =>
  document.documentElement.classList.contains("dark") ? "dark" : "light";

export const applyTheme = (theme: Theme): void => {
  document.documentElement.classList.toggle("dark", theme === "dark");
  localStorage.setItem(KEYS.theme, theme);
};

export const uid = (): string =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2) + Date.now().toString(36);
