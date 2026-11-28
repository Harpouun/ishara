import {
  Building2,
  CircleHelp,
  Coins,
  FileText,
  Hospital,
  Landmark,
  Pencil,
  Pill,
  Shield,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";

// Icon names come from the API (contexts.json, phrases). Unknown names fall back instead of breaking the tile.
const ICONS: Record<string, LucideIcon> = {
  pill: Pill,
  hospital: Hospital,
  bank: Landmark,
  building: Building2,
  shield: Shield,
  document: FileText,
  warning: TriangleAlert,
  coins: Coins,
  pencil: Pencil,
};

export function NamedIcon({ name, className }: { name: string; className?: string }) {
  const Icon = ICONS[name] ?? CircleHelp;
  return <Icon aria-hidden className={className} strokeWidth={1.75} />;
}
