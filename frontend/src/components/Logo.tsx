import clsx from "clsx";
import { useId } from "react";

/** Data hub (isometric cube around a central node) + spark (the copilot). Same drawing as public/favicon.svg. */
export function LogoMark({ className }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg viewBox="0 0 64 64" className={clsx("shrink-0", className)} aria-hidden>
      <defs>
        <linearGradient id={`${id}bg`} x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#0e221d" />
          <stop offset="1" stopColor="#020504" />
        </linearGradient>
        <linearGradient id={`${id}mint`} x1="14" y1="16" x2="46" y2="54" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#6cf7dc" />
          <stop offset="1" stopColor="#10b08e" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="15" fill={`url(#${id}bg)`} />
      <rect x="0.75" y="0.75" width="62.5" height="62.5" rx="14.25" fill="none" stroke="#22e6c2" strokeOpacity="0.3" strokeWidth="1.5" />
      <g fill="none" stroke={`url(#${id}mint)`} strokeWidth="4.2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M30 18 L44.7 26.5 L44.7 43.5 L30 52 L15.3 43.5 L15.3 26.5 Z" />
        <path d="M15.3 26.5 L30 35 L44.7 26.5 M30 35 L30 52" />
      </g>
      <circle cx="30" cy="35" r="3.6" fill="#ffffff" />
      <path d="M50 5.5 Q51.3 12.7 58.5 14 Q51.3 15.3 50 22.5 Q48.7 15.3 41.5 14 Q48.7 12.7 50 5.5 Z" fill="#ffffff" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark className="h-8 w-8" />
      <span className="text-[1.15rem] font-bold tracking-tight">
        DataHub <span className="text-accent">Copilot</span>
      </span>
    </div>
  );
}
