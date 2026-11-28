import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

type Tone = "signal" | "outline" | "solid" | "ghost" | "glass";

const TONES: Record<Tone, string> = {
  signal: "bg-signal text-on-signal shadow-[0_10px_24px_-12px_rgb(215_53_31/0.8)]",
  solid: "bg-ink text-paper",
  // A white card with a soft shadow: the standard secondary control on light screens.
  outline: "bg-surface text-ink shadow-card ring-1 ring-paper-line",
  ghost: "bg-paper-sunk text-ink",
  // Frosted glass for controls that float over the live camera (a real backdrop, not decoration).
  glass: "bg-white/16 text-white ring-1 ring-white/30 backdrop-blur-md",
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
  onDark = false,
  title,
}: {
  icon: ReactNode;
  label: string;
  onClick(): void;
  tone?: Tone;
  disabled?: boolean;
  size?: "md" | "lg";
  /** `lg` for the staff member's side, where every word is at least 24 px. */
  caption?: "sm" | "lg";
  /** Caption colour for buttons placed over the camera. */
  onDark?: boolean;
  /** Extra state for assistive tech and hover, such as "voice unavailable". */
  title?: string;
}) {
  return (
    <button type="button" onClick={onClick} disabled={disabled} title={title} className="group flex flex-col items-center gap-2 disabled:opacity-40">
      <span
        aria-hidden
        className={cn(
          "grid place-items-center rounded-full transition-[transform,box-shadow] duration-150 ease-out group-active:scale-95 group-disabled:group-active:scale-100",
          size === "lg" ? "size-20" : "size-16",
          TONES[tone],
        )}
      >
        {icon}
      </span>
      <span
        className={cn(
          "text-center leading-tight",
          // lg captions keep the 24 px floor of the staff side, but stay quiet so the message leads.
          caption === "lg" ? "max-w-32 text-2xl font-medium text-ink-soft" : "max-w-28 text-sm font-semibold",
          onDark && "text-white [text-shadow:0_1px_8px_rgb(0_0_0/0.6)]",
        )}
      >
        {label}
      </span>
    </button>
  );
}
