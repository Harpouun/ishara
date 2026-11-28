import { CircleHelp } from "lucide-react";
import { cn } from "@/lib/utils";

/*
  Bold, filled pictograms built from the signs people already know from Moroccan streets, so a person who
  cannot read still recognises the place: the green pharmacy cross, the blue hospital H, the police shield,
  the columned bank, the administration building with the flag. These real-world colors are the one place
  where more than the signal orange is allowed: they are wayfinding signs, not decoration.
*/

function star(cx: number, cy: number, outer: number, inner: number) {
  const points = Array.from({ length: 10 }, (_, i) => {
    const r = i % 2 === 0 ? outer : inner;
    const a = (Math.PI / 5) * i - Math.PI / 2;
    return `${(cx + r * Math.cos(a)).toFixed(2)},${(cy + r * Math.sin(a)).toFixed(2)}`;
  });
  return `M${points.join("L")}Z`;
}

const ICONS: Record<string, React.ReactNode> = {
  pill: (
    <>
      <rect x="4" y="4" width="56" height="56" rx="14" fill="#1e8e4e" />
      <rect x="25" y="12" width="14" height="40" rx="3" fill="#fff" />
      <rect x="12" y="25" width="40" height="14" rx="3" fill="#fff" />
    </>
  ),
  hospital: (
    <>
      <rect x="4" y="4" width="56" height="56" rx="14" fill="#1f5fbf" />
      <rect x="17" y="15" width="10" height="34" rx="2" fill="#fff" />
      <rect x="37" y="15" width="10" height="34" rx="2" fill="#fff" />
      <rect x="17" y="27" width="30" height="10" fill="#fff" />
    </>
  ),
  bank: (
    <g fill="#15130f">
      <path d="M32 5 L59 20 V24 H5 V20 Z" />
      <rect x="9" y="27" width="7" height="22" rx="1.5" />
      <rect x="21" y="27" width="7" height="22" rx="1.5" />
      <rect x="36" y="27" width="7" height="22" rx="1.5" />
      <rect x="48" y="27" width="7" height="22" rx="1.5" />
      <rect x="5" y="52" width="54" height="7" rx="2" />
      <circle cx="32" cy="16" r="3.5" fill="#f2eee5" />
    </g>
  ),
  building: (
    <>
      <rect x="31" y="4" width="3" height="22" fill="#15130f" />
      <rect x="34" y="5" width="20" height="13" rx="1" fill="#c1272d" />
      <path d={star(44, 11.5, 4.6, 1.9)} fill="none" stroke="#006233" strokeWidth="1.4" strokeLinejoin="round" />
      <rect x="6" y="26" width="52" height="34" rx="3" fill="#15130f" />
      {[12, 26, 40].flatMap((x) =>
        [31, 42].map((y) => <rect key={`${x}-${y}`} x={x} y={y} width="8" height="7" rx="1" fill="#f2eee5" />),
      )}
      <rect x="26" y="48" width="12" height="12" rx="1.5" fill="#f2eee5" />
    </>
  ),
  // Public place: a group of people on a street-sign plate, for anywhere that is not a specific office.
  people: (
    <>
      <rect x="4" y="4" width="56" height="56" rx="14" fill="#0f766e" />
      <g fill="#fff">
        <circle cx="21" cy="22" r="5.5" />
        <circle cx="43" cy="22" r="5.5" />
        <circle cx="32" cy="18" r="6.5" />
        <path d="M11 47 C11 37 16 31 21 31 C24 31 26 32 27 34 C24 37 23 41 23 47 Z" />
        <path d="M53 47 C53 37 48 31 43 31 C40 31 38 32 37 34 C40 37 41 41 41 47 Z" />
        <path d="M21 51 C21 38 26 28 32 28 C38 28 43 38 43 51 Z" />
      </g>
    </>
  ),
  shield: (
    <>
      <path d="M32 4 L56 12 V30 C56 45 45 55 32 60 C19 55 8 45 8 30 V12 Z" fill="#1f3f8f" />
      <path d={star(32, 31, 13, 5.4)} fill="#fff" />
    </>
  ),
};

/** A place pictogram. Decorative: the tile around it carries the accessible name. */
export function PlaceIcon({ name, className }: { name: string; className?: string }) {
  const icon = ICONS[name];
  if (!icon) return <CircleHelp aria-hidden className={className} strokeWidth={2} />;
  return (
    <svg viewBox="0 0 64 64" aria-hidden focusable="false" className={cn("shrink-0", className)}>
      {icon}
    </svg>
  );
}
