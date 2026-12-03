import { Loader2, X } from "lucide-react";
import { useState } from "react";
import { fetchHealth } from "../lib/api";
import type { Settings } from "../types";

interface Props {
  settings: Settings;
  onSave: (settings: Settings) => void;
  onClose: () => void;
}

function Toggle({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className={`relative h-5 w-9 shrink-0 rounded-full transition ${checked ? "bg-accent" : "bg-line"}`}
    >
      <span
        className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition ${checked ? "left-4.5" : "left-0.5"}`}
      />
    </button>
  );
}

export function SettingsDialog({ settings, onSave, onClose }: Props) {
  const [draft, setDraft] = useState(settings);
  const [test, setTest] = useState<{ state: "idle" | "loading" | "ok" | "error"; text?: string }>({ state: "idle" });
  const set = <K extends keyof Settings>(key: K, value: Settings[K]) => setDraft({ ...draft, [key]: value });

  const testConnection = async () => {
    setTest({ state: "loading" });
    try {
      const h = await fetchHealth(draft.apiBase);
      setTest({ state: "ok", text: `Connected · ${h.llm_backend === "hf" ? "GPU model" : "demo mode"} · ${h.data_source} data` });
    } catch (e) {
      setTest({ state: "error", text: (e as Error).message });
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className="w-full max-w-md rounded-2xl border border-line bg-card p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-5 flex items-center justify-between">
          <h2 className="text-xl font-bold tracking-tight">Settings</h2>
          <button onClick={onClose} className="rounded-lg p-1.5 text-muted hover:bg-line/60 hover:text-ink">
            <X className="h-4 w-4" />
          </button>
        </div>

        <label className="block text-sm font-medium">API URL</label>
        <p className="mb-2 text-xs text-muted">Leave empty when the UI is served by the API. Paste the Kaggle tunnel URL otherwise.</p>
        <div className="flex gap-2">
          <input
            value={draft.apiBase}
            onChange={(e) => set("apiBase", e.target.value.trim())}
            placeholder="https://xxxx.trycloudflare.com"
            className="min-w-0 flex-1 rounded-lg border border-line bg-canvas px-3 py-2 font-mono text-sm outline-none focus:border-accent"
          />
          <button onClick={testConnection} className="rounded-lg border border-line px-3 text-sm hover:border-accent/50">
            {test.state === "loading" ? <Loader2 className="h-4 w-4 animate-spin" /> : "Test"}
          </button>
        </div>
        {test.text && (
          <p className={`mt-1.5 text-xs ${test.state === "ok" ? "text-emerald-600" : "text-red-500"}`}>{test.text}</p>
        )}

        <div className="mt-6 space-y-4">
          <div className="flex items-center justify-between gap-4">
            <div>
              <div className="text-sm font-medium">Knowledge base (RAG)</div>
              <div className="text-xs text-muted">Retrieve schema, functions and similar rules</div>
            </div>
            <Toggle checked={draft.useRag} onChange={(v) => set("useRag", v)} />
          </div>
          <div className="flex items-center justify-between gap-4">
            <div>
              <div className="text-sm font-medium">Fine-tuned adapter (LoRA)</div>
              <div className="text-xs text-muted">Adapter v2: fewer invented calls, closer to real rules</div>
            </div>
            <Toggle checked={draft.useAdapter} onChange={(v) => set("useAdapter", v)} />
          </div>
          <div>
            <div className="flex justify-between text-sm font-medium">
              Temperature <span className="font-mono text-muted">{draft.temperature.toFixed(1)}</span>
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.1}
              value={draft.temperature}
              onChange={(e) => set("temperature", Number(e.target.value))}
              className="mt-2 w-full accent-[var(--color-accent)]"
            />
          </div>
          <div>
            <div className="flex justify-between text-sm font-medium">
              Max answer length <span className="font-mono text-muted">{draft.maxNewTokens} tokens</span>
            </div>
            <input
              type="range"
              min={128}
              max={2048}
              step={128}
              value={draft.maxNewTokens}
              onChange={(e) => set("maxNewTokens", Number(e.target.value))}
              className="mt-2 w-full accent-[var(--color-accent)]"
            />
          </div>
        </div>

        <div className="mt-7 flex justify-end gap-2">
          <button onClick={onClose} className="rounded-lg px-4 py-2 text-sm text-muted hover:text-ink">
            Cancel
          </button>
          <button
            onClick={() => onSave(draft)}
            className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-on-brand hover:opacity-90"
          >
            Save
          </button>
        </div>
      </div>
    </div>
  );
}
