import { forwardRef, type ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

type Variant = "signal" | "solid" | "outline" | "ghost";
type Size = "md" | "lg" | "xl";

const VARIANTS: Record<Variant, string> = {
  // Signal is the break color: reserved for the one action that moves the conversation forward.
  signal: "bg-signal text-on-signal hover:brightness-105 active:brightness-95",
  solid: "bg-ink text-paper hover:bg-ink-raised",
  outline: "border-2 border-current bg-transparent hover:bg-current/8",
  ghost: "bg-transparent hover:bg-current/8",
};

const SIZES: Record<Size, string> = {
  md: "min-h-12 px-4 text-base gap-2",
  lg: "min-h-14 px-6 text-lg gap-2.5",
  xl: "min-h-16 px-7 text-xl gap-3",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "solid", size = "md", className, type = "button", ...props },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={cn(
        "inline-flex select-none items-center justify-center rounded-full font-medium",
        "transition-[transform,filter,background-color] duration-150 ease-out active:scale-[0.97]",
        "disabled:cursor-not-allowed disabled:opacity-45 disabled:active:scale-100",
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
      {...props}
    />
  );
});
