import { CircleAlert, Info, WifiOff } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

const ICONS = { info: Info, alert: CircleAlert, offline: WifiOff } as const;

/** A calm inline message: icon plus words, never color alone, and announced to screen readers. */
export function Notice({
  kind = "info",
  tone = "paper",
  children,
  action,
  className,
}: {
  kind?: keyof typeof ICONS;
  tone?: "paper" | "ink";
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  const Icon = ICONS[kind];
  return (
    <div
      role={kind === "alert" ? "alert" : "status"}
      className={cn(
        "flex items-start gap-3 rounded-tile px-4 py-3 text-base",
        tone === "paper" ? "bg-paper-sunk text-ink" : "bg-ink-raised text-paper",
        className,
      )}
    >
      <Icon
        aria-hidden
        className={cn(
          "mt-0.5 size-5 shrink-0",
          kind === "alert" && (tone === "paper" ? "text-alert" : "text-alert-on-ink"),
        )}
        strokeWidth={2.25}
      />
      <div className="min-w-0 flex-1">{children}</div>
      {action}
    </div>
  );
}
