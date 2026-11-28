"use client";

import { motion } from "motion/react";
import { useId, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface SegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
  /** Language of the label when it differs from the surrounding text (language names in their own script). */
  lang?: string;
}

/**
 * A native radio group styled as an iOS segmented control: one indicator slides between options
 * (spring), labels keep their weight so nothing shifts. Keyboard arrows and screen readers come free.
 */
export function Segmented<T extends string>({
  legend,
  value,
  options,
  onChange,
  tone = "paper",
  hideLegend = false,
  disabled = false,
}: {
  legend: string;
  value: T;
  options: readonly SegmentedOption<T>[];
  onChange(value: T): void;
  tone?: "paper" | "ink";
  hideLegend?: boolean;
  disabled?: boolean;
}) {
  const name = useId();
  return (
    <fieldset className="min-w-0 disabled:opacity-45" disabled={disabled}>
      <legend className={cn("mb-2 text-base font-medium", hideLegend && "sr-only")}>{legend}</legend>
      <div className={cn("flex gap-1 rounded-2xl p-1", tone === "paper" ? "bg-paper-sunk" : "bg-ink-raised")}>
        {options.map((option) => {
          const checked = option.value === value;
          return (
            <label
              key={option.value}
              lang={option.lang}
              className={cn(
                "relative flex min-h-12 min-w-0 flex-1 cursor-pointer items-center justify-center rounded-xl px-3 text-base font-semibold whitespace-nowrap",
                "has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-(--focus)",
                checked ? (tone === "paper" ? "text-ink" : "text-ink") : tone === "paper" ? "text-ink-soft" : "text-paper-soft",
              )}
            >
              {checked && (
                <motion.span
                  layoutId={`seg-${name}`}
                  aria-hidden
                  transition={{ type: "spring", stiffness: 500, damping: 36 }}
                  className={cn("absolute inset-0 rounded-xl", tone === "paper" ? "bg-surface shadow-card" : "bg-paper")}
                />
              )}
              <input type="radio" className="sr-only" name={name} value={option.value} checked={checked} onChange={() => onChange(option.value)} />
              <span className="relative">{option.label}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
