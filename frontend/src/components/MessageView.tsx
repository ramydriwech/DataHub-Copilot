import clsx from "clsx";
import { AlertTriangle, Check, Copy, Library, RotateCcw } from "lucide-react";
import { useState } from "react";
import type { Message } from "../types";
import { LogoMark } from "./Logo";
import { Markdown } from "./Markdown";

interface Props {
  message: Message;
  isLast: boolean;
  onShowSources: (message: Message) => void;
  onRegenerate: () => void;
}

function formatMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;
}

export function MessageView({ message, isLast, onShowSources, onRegenerate }: Props) {
  const [copied, setCopied] = useState(false);

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-panel px-4 py-2.5 text-[15px] leading-relaxed">
          {message.content}
        </div>
      </div>
    );
  }

  const copy = async () => {
    await navigator.clipboard.writeText(message.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  const nSources = message.sources?.items.length ?? 0;
  const waiting = message.streaming && !message.content;

  return (
    <div className="group flex gap-3">
      <LogoMark className="mt-0.5 h-7 w-7" />
      <div className="min-w-0 flex-1">
        {waiting ? (
          <div className="flex items-center gap-2 py-1 text-sm text-muted">
            <span className="flex gap-1">
              {[0, 1, 2].map((i) => (
                <span
                  key={i}
                  className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent"
                  style={{ animationDelay: `${i * 0.15}s` }}
                />
              ))}
            </span>
            {message.sources ? `Read ${nSources} documents, writing…` : "Searching the knowledge base…"}
          </div>
        ) : (
          <div className={clsx("answer", message.streaming && "streaming-caret")}>
            <Markdown text={message.content} />
          </div>
        )}

        {message.error && (
          <div className="mt-3 flex items-start gap-2 rounded-xl border border-red-300/60 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            {message.error}
          </div>
        )}

        {!message.streaming && (
          <div className="mt-2 flex flex-wrap items-center gap-1 text-xs text-muted">
            <button onClick={copy} className="rounded-md p-1.5 transition hover:bg-line/60 hover:text-ink" title="Copy">
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            </button>
            {isLast && (
              <button
                onClick={onRegenerate}
                className="rounded-md p-1.5 transition hover:bg-line/60 hover:text-ink"
                title="Regenerate"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            )}
            {nSources > 0 && (
              <button
                onClick={() => onShowSources(message)}
                className="flex items-center gap-1 rounded-md px-2 py-1 transition hover:bg-line/60 hover:text-ink"
              >
                <Library className="h-3.5 w-3.5" />
                {nSources} sources
              </button>
            )}
            {message.stats && (
              <span className="ml-1 opacity-0 transition group-hover:opacity-100">
                retrieval {formatMs(message.stats.retrieval_ms)} · first token {formatMs(message.stats.first_token_ms)} ·
                total {formatMs(message.stats.total_ms)}
                {message.stats.stopped && " · stopped"}
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
