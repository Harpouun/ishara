import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A large round icon button with a small caption: the icon carries the meaning, the caption helps readers. */
export function IconButton({
  icon,
  label,
  onClick,
  tone = "outline",
  disabled,
  size = "md",
}: {
  icon: ReactNode;
  label: string;
  onClick(): void;
  tone?: "signal" | "outline" | "solid" | "ghost";
  disabled?: boolean;
  size?: "md" | "lg";
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="group flex flex-col items-center gap-1.5 disabled:opacity-45"
    >
      <span
        aria-hidden
        className={cn(
          "grid place-items-center rounded-full transition-transform duration-150 group-active:scale-95",
          size === "lg" ? "size-20" : "size-16",
          tone === "signal" && "bg-signal text-on-signal",
          tone === "solid" && "bg-ink text-paper",
          tone === "outline" && "border-[3px] border-ink bg-paper text-ink",
          tone === "ghost" && "bg-paper-sunk text-ink",
        )}
      >
        {icon}
      </span>
      <span className="max-w-28 text-center text-sm leading-tight font-medium">{label}</span>
    </button>
  );
}
