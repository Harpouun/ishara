import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

type Tone = "signal" | "outline" | "solid" | "ghost" | "outline-ink";

const TONES: Record<Tone, string> = {
  signal: "bg-signal text-on-signal",
  solid: "bg-ink text-paper",
  outline: "border-[3px] border-ink bg-paper text-ink",
  ghost: "bg-paper-sunk text-ink",
  // For the staff member's ink surface: a paper ring that reads as a control without competing with the mic.
  "outline-ink": "border-[3px] border-paper/80 bg-ink-raised text-paper group-hover:border-paper",
};

/** A large round icon button with a caption: the icon carries the meaning, the caption helps readers. */
export function IconButton({
  icon,
  label,
  onClick,
  tone = "outline",
  disabled,
  size = "md",
  caption = "sm",
}: {
  icon: ReactNode;
  label: string;
  onClick(): void;
  tone?: Tone;
  disabled?: boolean;
  size?: "md" | "lg";
  /** `lg` for the staff member's side, where every word is at least 24 px. */
  caption?: "sm" | "lg";
}) {
  return (
    <button type="button" onClick={onClick} disabled={disabled} className="group flex flex-col items-center gap-2 disabled:opacity-40">
      <span
        aria-hidden
        className={cn(
          "grid place-items-center rounded-full transition-[transform,border-color] duration-150 ease-out group-active:scale-95 group-disabled:group-active:scale-100",
          size === "lg" ? "size-20" : "size-16",
          TONES[tone],
        )}
      >
        {icon}
      </span>
      <span className={cn("text-center leading-tight font-medium", caption === "lg" ? "max-w-32 text-2xl" : "max-w-28 text-sm")}>{label}</span>
    </button>
  );
}
