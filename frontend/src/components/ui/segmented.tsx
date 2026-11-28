"use client";

import { useId, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface SegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
  /** Language of the label when it differs from the surrounding text (language names in their own script). */
  lang?: string;
}

/** A native radio group styled as segments: keyboard arrows, screen readers and forms work for free. */
export function Segmented<T extends string>({
  legend,
  value,
  options,
  onChange,
  tone = "paper",
  hideLegend = false,
  stacked = false,
  disabled = false,
}: {
  legend: string;
  value: T;
  options: readonly SegmentedOption<T>[];
  onChange(value: T): void;
  tone?: "paper" | "ink";
  hideLegend?: boolean;
  /** One option per line, for narrow columns. */
  stacked?: boolean;
  disabled?: boolean;
}) {
  const name = useId();
  return (
    <fieldset className="min-w-0 disabled:opacity-45" disabled={disabled}>
      <legend className={cn("mb-2 text-base font-medium", hideLegend && "sr-only")}>{legend}</legend>
      <div
        className={cn(
          "flex gap-1 p-1",
          stacked ? "flex-col rounded-[1.75rem]" : "flex-nowrap rounded-full",
          tone === "paper" ? "bg-paper-sunk" : "bg-ink-raised",
        )}
      >
        {options.map((option) => {
          const checked = option.value === value;
          return (
            <label
              key={option.value}
              lang={option.lang}
              className={cn(
                "relative flex min-h-12 min-w-0 flex-1 cursor-pointer items-center justify-center rounded-full px-3 text-base font-medium whitespace-nowrap",
                "transition-colors duration-150 has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-(--focus)",
                checked
                  ? tone === "paper"
                    ? "bg-ink text-paper"
                    : "bg-paper text-ink"
                  : tone === "paper"
                    ? "text-ink hover:bg-paper-line/40"
                    : "text-paper hover:bg-ink-line/60",
              )}
            >
              <input
                type="radio"
                className="sr-only"
                name={name}
                value={option.value}
                checked={checked}
                onChange={() => onChange(option.value)}
              />
              {option.label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
