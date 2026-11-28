import { CircleHelp } from "lucide-react";
import { cn } from "@/lib/utils";

/*
  One icon language for every place: a coloured rounded-square tile with a bold white glyph, like an
  iOS Settings grid. Glyph and colour come from the signs people already know from Moroccan streets
  (the green pharmacy cross, the blue hospital H, the police shield), so a person who cannot read still
  recognises the place. These real-world colours are the one place where more than record-red is
  allowed: they are wayfinding signs, not decoration.
*/

function star(cx: number, cy: number, outer: number, inner: number) {
  const points = Array.from({ length: 10 }, (_, i) => {
    const r = i % 2 === 0 ? outer : inner;
    const a = (Math.PI / 5) * i - Math.PI / 2;
    return `${(cx + r * Math.cos(a)).toFixed(2)},${(cy + r * Math.sin(a)).toFixed(2)}`;
  });
  return `M${points.join("L")}Z`;
}

const TILE: Record<string, string> = {
  pill: "#1f9d55",
  hospital: "#2563eb",
  bank: "#0f3d6e",
  building: "#c1272d",
  shield: "#1e3a8a",
  people: "#0f766e",
};

const GLYPHS: Record<string, React.ReactNode> = {
  pill: (
    <>
      <rect x="26" y="13" width="12" height="38" rx="3" />
      <rect x="13" y="26" width="38" height="12" rx="3" />
    </>
  ),
  hospital: (
    <>
      <rect x="18" y="15" width="9" height="34" rx="2" />
      <rect x="37" y="15" width="9" height="34" rx="2" />
      <rect x="18" y="27.5" width="28" height="9" />
    </>
  ),
  bank: (
    <>
      <path d="M32 12 L52 22 V25 H12 V22 Z" />
      <rect x="16" y="28" width="5" height="16" rx="1" />
      <rect x="25.5" y="28" width="5" height="16" rx="1" />
      <rect x="33.5" y="28" width="5" height="16" rx="1" />
      <rect x="43" y="28" width="5" height="16" rx="1" />
      <rect x="12" y="47" width="40" height="5" rx="1.5" />
    </>
  ),
  // Administration: a public building under the national star.
  building: (
    <>
      <path d={star(32, 17, 6.5, 2.6)} />
      <rect x="14" y="28" width="36" height="24" rx="2" />
      <rect x="27" y="40" width="10" height="12" rx="1.5" fill="currentColor" />
      <rect x="18" y="32" width="6" height="5" rx="1" fill="currentColor" />
      <rect x="40" y="32" width="6" height="5" rx="1" fill="currentColor" />
    </>
  ),
  shield: (
    <>
      <path d="M32 12 L48 18 V31 C48 41 41 48 32 52 C23 48 16 41 16 31 V18 Z" />
      <path d={star(32, 31, 8, 3.3)} fill="currentColor" />
    </>
  ),
  people: (
    <>
      <circle cx="21" cy="23" r="5" />
      <circle cx="43" cy="23" r="5" />
      <circle cx="32" cy="19.5" r="6" />
      <path d="M12 46 C12 37 16 32 21 32 C24 32 26 33 27 35 C24 38 23 41 23 46 Z" />
      <path d="M52 46 C52 37 48 32 43 32 C40 32 38 33 37 35 C40 38 41 41 41 46 Z" />
      <path d="M22 50 C22 38 26 29 32 29 C38 29 42 38 42 50 Z" />
    </>
  ),
};

/** A place pictogram. Decorative: the tile around it carries the accessible name. */
export function PlaceIcon({ name, className }: { name: string; className?: string }) {
  const glyph = GLYPHS[name];
  if (!glyph) return <CircleHelp aria-hidden className={className} strokeWidth={2} />;
  // currentColor is the tile colour, so cut-outs inside a glyph (windows, the star on the shield) show the tile.
  return (
    <svg viewBox="0 0 64 64" aria-hidden focusable="false" className={cn("shrink-0", className)} style={{ color: TILE[name] }}>
      <rect x="2" y="2" width="60" height="60" rx="16" fill="currentColor" />
      <g fill="#fff">{glyph}</g>
    </svg>
  );
}
