import clsx from "clsx";
import { ArrowUp, BookOpen, Square } from "lucide-react";
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";

export interface ComposerHandle {
  setText: (text: string) => void;
  focus: () => void;
}

interface Props {
  streaming: boolean;
  useRag: boolean;
  onToggleRag: () => void;
  onSend: (text: string) => void;
  onStop: () => void;
}

export const Composer = forwardRef<ComposerHandle, Props>(function Composer(p, ref) {
  const [text, setText] = useState("");
  const area = useRef<HTMLTextAreaElement>(null);

  useImperativeHandle(ref, () => ({
    setText: (t) => {
      setText(t);
      requestAnimationFrame(() => area.current?.focus());
    },
    focus: () => area.current?.focus(),
  }));

  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 280)}px`;
  }, [text]);

  const submit = () => {
    const value = text.trim();
    if (!value || p.streaming) return;
    p.onSend(value);
    setText("");
  };

  return (
    <div className="mx-auto w-full max-w-3xl px-4 pb-3">
      <div className="rounded-3xl border border-line bg-card shadow-[0_2px_12px_rgba(0,0,0,0.05)] transition focus-within:border-accent/50">
        <textarea
          ref={area}
          value={text}
          rows={1}
          autoFocus
          placeholder="Ask DataHub Copilot to write, explain or fix a business rule…"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          className="scrollbar-thin block max-h-72 w-full resize-none bg-transparent px-5 pt-4 pb-2 text-[15px] outline-none placeholder:text-muted/80"
        />
        <div className="flex items-center justify-between px-3 pb-3">
          <button
            onClick={p.onToggleRag}
            title="Ground answers in the DataHub knowledge base"
            className={clsx(
              "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition",
              p.useRag
                ? "border-accent/40 bg-accent-soft/60 text-accent"
                : "border-line text-muted hover:text-ink",
            )}
          >
            <BookOpen className="h-3.5 w-3.5" />
            Knowledge base {p.useRag ? "on" : "off"}
          </button>
          {p.streaming ? (
            <button
              onClick={p.onStop}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-ink text-canvas transition hover:opacity-80"
              title="Stop generating"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
            </button>
          ) : (
            <button
              onClick={submit}
              disabled={!text.trim()}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-brand text-on-brand transition hover:opacity-90 disabled:opacity-30"
              title="Send (Enter)"
            >
              <ArrowUp className="h-4.5 w-4.5" />
            </button>
          )}
        </div>
      </div>
      <p className="mt-2 text-center text-[11px] text-muted">
        DataHub Copilot can make mistakes. Review generated rules before deploying them.
      </p>
    </div>
  );
});
