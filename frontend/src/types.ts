export type Role = "user" | "assistant";

export type SourceKind = "function" | "method" | "service" | "schema" | "language" | "rule";
export type SourceOrigin = "exact" | "usage" | "semantic" | "expansion";

export interface SourceItem {
  id: string;
  kind: SourceKind;
  title: string;
  score: number;
  origin: SourceOrigin;
  preview: string;
}

export interface Sources {
  entities: Record<string, string[]>;
  items: SourceItem[];
}

export interface Stats {
  retrieval_ms: number;
  first_token_ms: number;
  total_ms: number;
  chunks: number;
  stopped: boolean;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  sources?: Sources;
  stats?: Stats;
  error?: string;
  streaming?: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  messages: Message[];
  createdAt: number;
  updatedAt: number;
}

export interface Settings {
  apiBase: string;
  useRag: boolean;
  useAdapter: boolean;
  temperature: number;
  maxNewTokens: number;
}

export interface Health {
  status: string;
  version: string;
  llm_backend: "mock" | "hf";
  model: string | null;
  adapter: boolean;
  data_source: "private" | "sample";
  embedding_model: string;
  catalog: Record<string, number>;
}

export type StreamEvent =
  | ({ type: "sources" } & Sources)
  | { type: "token"; text: string }
  | { type: "done"; stats: Stats }
  | { type: "error"; message: string };
