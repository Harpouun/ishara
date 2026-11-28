import { VIBRATION } from "@/lib/settings";

/** Vibration is an extra channel next to the visual cue, never the only one. Silently absent on iOS. */
export function vibrate(pattern: keyof typeof VIBRATION) {
  if (typeof navigator !== "undefined" && "vibrate" in navigator) navigator.vibrate([...VIBRATION[pattern]]);
}
