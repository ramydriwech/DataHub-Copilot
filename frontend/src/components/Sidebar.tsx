import clsx from "clsx";
import { MessageSquare, Moon, PanelLeftClose, Plus, Settings2, Sun, Trash2 } from "lucide-react";
import type { Conversation, Health } from "../types";
import { Wordmark } from "./Logo";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  health: Health | null;
  healthError: string | null;
  theme: "light" | "dark";
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  onOpenSettings: () => void;
  onToggleTheme: () => void;
  onClose: () => void;
}

function groupLabel(ts: number): string {
  const day = 24 * 3600 * 1000;
  const age = Date.now() - ts;
  if (age < day) return "Today";
  if (age < 7 * day) return "Previous 7 days";
  return "Older";
}

export function ModelStatus({ health, error }: { health: Health | null; error: string | null }) {
  let dot = "bg-amber-400";
  let label = "Connecting…";
  let detail = "";
  if (error) {
    dot = "bg-red-500";
    label = "Backend offline";
    detail = "Check the API URL in settings";
  } else if (health) {
    if (health.llm_backend === "hf") {
      dot = "bg-emerald-500";
      label = health.adapter ? "Qwen2.5-Coder 7B + DataHub Copilot LoRA" : "Qwen2.5-Coder 7B (base)";
    } else {
      dot = "bg-sky-500";
      label = "Demo mode · retrieval only";
    }
    detail = `${health.data_source === "private" ? "DataHub" : "Sample"} knowledge base · ${health.catalog.functions} functions · ${health.catalog.fields} fields`;
  }
  return (
    <div className="flex items-start gap-2 text-xs">
      <span className={clsx("mt-1 h-2 w-2 shrink-0 rounded-full", dot)} />
      <div className="min-w-0">
        <div className="truncate font-medium text-ink">{label}</div>
        {detail && <div className="truncate text-muted">{detail}</div>}
      </div>
    </div>
  );
}

export function Sidebar(p: Props) {
  const groups = new Map<string, Conversation[]>();
  for (const c of [...p.conversations].sort((a, b) => b.updatedAt - a.updatedAt)) {
    const label = groupLabel(c.updatedAt);
    groups.set(label, [...(groups.get(label) ?? []), c]);
  }

  return (
    <aside className="flex h-full w-72 flex-col border-r border-line bg-panel">
      <div className="flex items-center justify-between px-4 pb-2 pt-4">
        <Wordmark />
        <button
          onClick={p.onClose}
          className="rounded-lg p-1.5 text-muted transition hover:bg-line/60 hover:text-ink"
          title="Hide sidebar"
        >
          <PanelLeftClose className="h-4.5 w-4.5" />
        </button>
      </div>

      <div className="px-3 py-2">
        <button
          onClick={p.onNew}
          className="flex w-full items-center gap-2 rounded-xl border border-line bg-card px-3 py-2 text-sm font-medium shadow-sm transition hover:border-accent/50"
        >
          <Plus className="h-4 w-4 text-accent" /> New chat
        </button>
      </div>

      <nav className="scrollbar-thin flex-1 overflow-y-auto px-3 pb-3">
        {p.conversations.length === 0 && (
          <p className="px-2 pt-4 text-xs text-muted">Your conversations are stored locally in this browser.</p>
        )}
        {[...groups.entries()].map(([label, items]) => (
          <div key={label} className="mt-3">
            <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-muted">{label}</div>
            {items.map((c) => (
              <div
                key={c.id}
                className={clsx(
                  "group flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm transition",
                  c.id === p.activeId ? "bg-line/70 text-ink" : "text-ink/80 hover:bg-line/40",
                )}
                onClick={() => p.onSelect(c.id)}
              >
                <MessageSquare className="h-3.5 w-3.5 shrink-0 text-muted" />
                <span className="flex-1 truncate">{c.title}</span>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    p.onDelete(c.id);
                  }}
                  className="hidden rounded p-0.5 text-muted hover:text-red-500 group-hover:block"
                  title="Delete"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        ))}
      </nav>

      <div className="space-y-3 border-t border-line px-4 py-3">
        <ModelStatus health={p.health} error={p.healthError} />
        <div className="flex gap-1">
          <button
            onClick={p.onOpenSettings}
            className="flex flex-1 items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-muted transition hover:bg-line/60 hover:text-ink"
          >
            <Settings2 className="h-4 w-4" /> Settings
          </button>
          <button
            onClick={p.onToggleTheme}
            className="rounded-lg px-2 py-1.5 text-muted transition hover:bg-line/60 hover:text-ink"
            title="Toggle theme"
          >
            {p.theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </div>
    </aside>
  );
}
