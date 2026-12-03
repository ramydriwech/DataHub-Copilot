import { Bug, Code2, Database, Lightbulb } from "lucide-react";
import { LogoMark } from "./Logo";

const SUGGESTIONS = [
  {
    icon: Code2,
    title: "Write a rule",
    prompt: "Write a business rule that loads all active portfolios with getObjects and stores their ids in the server cache.",
  },
  {
    icon: Lightbulb,
    title: "Explain a script",
    prompt:
      'Explain this script:\n```dsl\ns := obj1.SECURITY_CODE[CODE_TYPE="TICKER"].CODE_VALUE;\nwhile (startswith(s, "0") and strlen(s) > 6) { s := strsub(s, 1); }\nobj1.SECURITY_CODE[CODE_TYPE="TICKER"].CODE_VALUE := s;\n```',
  },
  {
    icon: Database,
    title: "Explore the data model",
    prompt: "Which fields are mandatory when I create a trade, and in which table are they stored?",
  },
  {
    icon: Bug,
    title: "Debug",
    prompt: "Why does this fail?\n```dsl\nforeach t in objects { t.cancel() }\n```",
  },
];

export function EmptyState({ onPick }: { onPick: (prompt: string) => void }) {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center px-6 pb-10">
      <LogoMark className="mb-5 h-12 w-12" />
      <h1 className="text-center text-3xl font-bold tracking-tight sm:text-4xl">
        Which business rule are we <span className="text-accent">writing today?</span>
      </h1>
      <p className="mt-3 max-w-xl text-center text-sm text-muted">
        DataHub Copilot writes, explains and debugs DataHub business-rule scripts, grounded in the platform's schema,
        functions, services and existing rules.
      </p>
      <div className="mt-8 grid w-full gap-3 sm:grid-cols-2">
        {SUGGESTIONS.map(({ icon: Icon, title, prompt }) => (
          <button
            key={title}
            onClick={() => onPick(prompt)}
            className="group rounded-2xl border border-line bg-card/70 p-4 backdrop-blur-sm text-left shadow-sm transition hover:-translate-y-0.5 hover:border-accent/50 hover:shadow-md"
          >
            <div className="flex items-center gap-2 text-sm font-medium">
              <Icon className="h-4 w-4 text-accent" />
              {title}
            </div>
            <p className="mt-1.5 line-clamp-2 text-xs text-muted">{prompt.replace(/```dsl\n?|```/g, "")}</p>
          </button>
        ))}
      </div>
    </div>
  );
}
