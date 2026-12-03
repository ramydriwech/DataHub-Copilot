import clsx from "clsx";
import { Box, ChevronRight, FileCode2, FunctionSquare, Server, Sigma, Table2, X } from "lucide-react";
import { useState } from "react";
import type { SourceItem, SourceKind, Sources } from "../types";

const KIND_META: Record<SourceKind, { label: string; icon: typeof Box }> = {
  function: { label: "Functions", icon: FunctionSquare },
  method: { label: "Methods", icon: Sigma },
  service: { label: "Services", icon: Server },
  schema: { label: "Data model", icon: Table2 },
  language: { label: "Language reference", icon: Box },
  rule: { label: "Similar rules", icon: FileCode2 },
};
const ORDER: SourceKind[] = ["function", "method", "service", "schema", "language", "rule"];

const ORIGIN_STYLE = {
  exact: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
  usage: "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-300",
  semantic: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-300",
  expansion: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
} as const;

function SourceRow({ item }: { item: SourceItem }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-lg border border-line bg-card">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-3 py-2 text-left">
        <ChevronRight className={clsx("h-3.5 w-3.5 shrink-0 text-muted transition", open && "rotate-90")} />
        <span className="min-w-0 flex-1 truncate font-mono text-[13px]">{item.title}</span>
        <span className={clsx("rounded-full px-1.5 py-0.5 text-[10px] font-medium", ORIGIN_STYLE[item.origin])}>
          {item.origin}
        </span>
        {item.origin === "semantic" && (
          <span className="w-9 text-right text-[11px] tabular-nums text-muted">{item.score.toFixed(2)}</span>
        )}
      </button>
      {open && (
        <pre className="scrollbar-thin max-h-64 overflow-auto whitespace-pre-wrap border-t border-line px-3 py-2 font-mono text-[12px] leading-relaxed text-muted">
          {item.preview}
        </pre>
      )}
    </div>
  );
}

export function SourcesPanel({ sources, onClose }: { sources: Sources; onClose: () => void }) {
  const entities = Object.entries(sources.entities).filter(([, v]) => v.length > 0);
  return (
    <aside className="flex h-full w-[22rem] flex-col border-l border-line bg-panel">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <div>
          <div className="text-sm font-semibold">Sources</div>
          <div className="text-xs text-muted">{sources.items.length} documents given to the model</div>
        </div>
        <button onClick={onClose} className="rounded-lg p-1.5 text-muted transition hover:bg-line/60 hover:text-ink">
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="scrollbar-thin flex-1 space-y-5 overflow-y-auto px-4 py-4">
        {entities.length > 0 && (
          <section>
            <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted">Detected identifiers</h3>
            <div className="flex flex-wrap gap-1.5">
              {entities.flatMap(([kind, names]) =>
                names.map((n) => (
                  <span
                    key={`${kind}:${n}`}
                    title={kind}
                    className="rounded-md border border-line bg-card px-1.5 py-0.5 font-mono text-[11px]"
                  >
                    {n}
                  </span>
                )),
              )}
            </div>
          </section>
        )}

        {ORDER.map((kind) => {
          const items = sources.items.filter((i) => i.kind === kind);
          if (items.length === 0) return null;
          const { label, icon: Icon } = KIND_META[kind];
          return (
            <section key={kind}>
              <h3 className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                <Icon className="h-3.5 w-3.5" /> {label} <span className="font-normal">({items.length})</span>
              </h3>
              <div className="space-y-1.5">
                {items.map((i) => (
                  <SourceRow key={i.id} item={i} />
                ))}
              </div>
            </section>
          );
        })}

        <p className="text-[11px] leading-relaxed text-muted">
          <b>exact</b>: identifier found verbatim in your message · <b>usage</b>: function called by the similar rules ·{" "}
          <b>semantic</b>: vector search (cosine similarity) · <b>expansion</b>: mandatory fields of the tables involved.
        </p>
      </div>
    </aside>
  );
}
