import { PanelLeftOpen, SquarePen } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Composer, type ComposerHandle } from "./components/Composer";
import { EmptyState } from "./components/EmptyState";
import { MessageView } from "./components/MessageView";
import { SettingsDialog } from "./components/SettingsDialog";
import { Sidebar } from "./components/Sidebar";
import { SourcesPanel } from "./components/SourcesPanel";
import { fetchHealth, streamChat } from "./lib/api";
import {
  applyTheme,
  currentTheme,
  loadConversations,
  loadSettings,
  saveConversations,
  saveSettings,
  uid,
  type Theme,
} from "./lib/storage";
import type { Conversation, Health, Message, Settings } from "./types";

function titleFrom(text: string): string {
  const firstLine = text.replace(/```[\s\S]*?```/g, " ").split("\n").find((l) => l.trim()) ?? "New chat";
  const line = firstLine.trim();
  if (line.length <= 60) return line || "New chat";
  return line.slice(0, 60).replace(/\s+\S*$/, "") + "…"; // cut on a word boundary
}

export default function App() {
  const [conversations, setConversations] = useState<Conversation[]>(loadConversations);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [theme, setTheme] = useState<Theme>(currentTheme);
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth >= 900);
  const [sourcesMsgId, setSourcesMsgId] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [streaming, setStreaming] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const composerRef = useRef<ComposerHandle>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);

  const active = conversations.find((c) => c.id === activeId) ?? null;
  const sourcesMessage = useMemo(
    () => active?.messages.find((m) => m.id === sourcesMsgId && m.sources) ?? null,
    [active, sourcesMsgId],
  );

  // ---- persistence & health
  useEffect(() => {
    if (!streaming) saveConversations(conversations);
  }, [conversations, streaming]);

  useEffect(() => {
    let cancelled = false;
    const check = () =>
      fetchHealth(settings.apiBase)
        .then((h) => !cancelled && (setHealth(h), setHealthError(null)))
        .catch((e: Error) => !cancelled && (setHealth(null), setHealthError(e.message)));
    check();
    const timer = setInterval(check, 30_000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [settings.apiBase]);

  // ---- auto-scroll while streaming, unless the user scrolled up
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickToBottom.current) el.scrollTop = el.scrollHeight;
  }, [active?.messages]);

  const patchMessage = useCallback((convId: string, msgId: string, patch: (m: Message) => Message) => {
    setConversations((prev) =>
      prev.map((c) =>
        c.id !== convId ? c : { ...c, updatedAt: Date.now(), messages: c.messages.map((m) => (m.id === msgId ? patch(m) : m)) },
      ),
    );
  }, []);

  const run = useCallback(
    async (convId: string, history: Message[]) => {
      const assistant: Message = { id: uid(), role: "assistant", content: "", streaming: true };
      setConversations((prev) =>
        prev.map((c) => (c.id === convId ? { ...c, updatedAt: Date.now(), messages: [...history, assistant] } : c)),
      );
      const controller = new AbortController();
      abortRef.current = controller;
      setStreaming(true);
      stickToBottom.current = true;
      try {
        await streamChat(
          settings,
          history.map(({ role, content }) => ({ role, content })),
          (event) => {
            if (event.type === "sources") {
              patchMessage(convId, assistant.id, (m) => ({ ...m, sources: { entities: event.entities, items: event.items } }));
            } else if (event.type === "token") {
              patchMessage(convId, assistant.id, (m) => ({ ...m, content: m.content + event.text }));
            } else if (event.type === "done") {
              patchMessage(convId, assistant.id, (m) => ({ ...m, stats: event.stats, streaming: false }));
            } else if (event.type === "error") {
              patchMessage(convId, assistant.id, (m) => ({ ...m, error: event.message, streaming: false }));
            }
          },
          controller.signal,
        );
      } catch (e) {
        const aborted = controller.signal.aborted;
        patchMessage(convId, assistant.id, (m) => ({
          ...m,
          streaming: false,
          error: aborted ? undefined : `Could not reach DataHub Copilot: ${(e as Error).message}`,
        }));
      } finally {
        patchMessage(convId, assistant.id, (m) => ({ ...m, streaming: false }));
        abortRef.current = null;
        setStreaming(false);
      }
    },
    [settings, patchMessage],
  );

  const send = (text: string) => {
    const user: Message = { id: uid(), role: "user", content: text };
    let conv = active;
    if (!conv) {
      conv = { id: uid(), title: titleFrom(text), messages: [], createdAt: Date.now(), updatedAt: Date.now() };
      setConversations((prev) => [conv!, ...prev]);
      setActiveId(conv.id);
    }
    void run(conv.id, [...conv.messages, user]);
  };

  const regenerate = () => {
    if (!active || streaming) return;
    const msgs = [...active.messages];
    while (msgs.length && msgs[msgs.length - 1].role === "assistant") msgs.pop();
    if (msgs.length) void run(active.id, msgs);
  };

  const newChat = () => {
    abortRef.current?.abort();
    setActiveId(null);
    setSourcesMsgId(null);
    composerRef.current?.focus();
  };

  const deleteChat = (id: string) => {
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (id === activeId) newChat();
  };

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };

  return (
    <div className="flex h-full overflow-hidden">
      {sidebarOpen && (
        <Sidebar
          conversations={conversations}
          activeId={activeId}
          health={health}
          healthError={healthError}
          theme={theme}
          onSelect={(id) => {
            setActiveId(id);
            setSourcesMsgId(null);
          }}
          onNew={newChat}
          onDelete={deleteChat}
          onOpenSettings={() => setSettingsOpen(true)}
          onToggleTheme={toggleTheme}
          onClose={() => setSidebarOpen(false)}
        />
      )}

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-1 px-3">
          {!sidebarOpen && (
            <>
              <button
                onClick={() => setSidebarOpen(true)}
                className="rounded-lg p-1.5 text-muted hover:bg-line/60 hover:text-ink"
                title="Show sidebar"
              >
                <PanelLeftOpen className="h-4.5 w-4.5" />
              </button>
              <button onClick={newChat} className="rounded-lg p-1.5 text-muted hover:bg-line/60 hover:text-ink" title="New chat">
                <SquarePen className="h-4.5 w-4.5" />
              </button>
            </>
          )}
          <div className="ml-2 truncate text-sm font-medium text-ink/80">{active?.title}</div>
        </header>

        {active && active.messages.length > 0 ? (
          <div
            ref={scrollRef}
            onScroll={(e) => {
              const el = e.currentTarget;
              stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
            }}
            className="scrollbar-thin flex-1 overflow-y-auto"
          >
            <div className="mx-auto max-w-3xl space-y-8 px-4 pb-10 pt-4">
              {active.messages.map((m, i) => (
                <MessageView
                  key={m.id}
                  message={m}
                  isLast={i === active.messages.length - 1}
                  onShowSources={(msg) => setSourcesMsgId(msg.id)}
                  onRegenerate={regenerate}
                />
              ))}
            </div>
          </div>
        ) : (
          <EmptyState onPick={(p) => composerRef.current?.setText(p)} />
        )}

        <Composer
          ref={composerRef}
          streaming={streaming}
          useRag={settings.useRag}
          onToggleRag={() => {
            const next = { ...settings, useRag: !settings.useRag };
            setSettings(next);
            saveSettings(next);
          }}
          onSend={send}
          onStop={() => abortRef.current?.abort()}
        />
      </main>

      {sourcesMessage?.sources && <SourcesPanel sources={sourcesMessage.sources} onClose={() => setSourcesMsgId(null)} />}

      {settingsOpen && (
        <SettingsDialog
          settings={settings}
          onClose={() => setSettingsOpen(false)}
          onSave={(s) => {
            setSettings(s);
            saveSettings(s);
            setSettingsOpen(false);
          }}
        />
      )}
    </div>
  );
}
