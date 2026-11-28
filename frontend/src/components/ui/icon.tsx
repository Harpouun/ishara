import { CircleHelp, Coins, FileText, Pencil, Pill, TriangleAlert, type LucideIcon } from "lucide-react";

// Phrase icon names come from the API (phrases/<context>.json); places use PlaceIcon. Unknown names fall
// back instead of breaking the tile.
const ICONS: Record<string, LucideIcon> = {
  pill: Pill,
  document: FileText,
  warning: TriangleAlert,
  coins: Coins,
  pencil: Pencil,
};

export function NamedIcon({ name, className }: { name: string; className?: string }) {
  const Icon = ICONS[name] ?? CircleHelp;
  return <Icon aria-hidden className={className} strokeWidth={1.75} />;
}
