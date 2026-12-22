import {
  Antenna,
  Building2,
  Clapperboard,
  Factory,
  GraduationCap,
  HardHat,
  HeartPulse,
  Landmark,
  type LucideIcon,
  MessagesSquare,
  MonitorCog,
  ShoppingCart,
  Store,
  Truck,
  WalletCards,
  Zap,
} from "lucide-react";

const SIGNS: Record<string, LucideIcon> = {
  software: MonitorCog,
  ecommerce: ShoppingCart,
  fintech: WalletCards,
  banking: Landmark,
  retail: Store,
  manufacturing: Factory,
  telecom: Antenna,
  health: HeartPulse,
  education: GraduationCap,
  media: Clapperboard,
  logistics: Truck,
  energy: Zap,
  construction: HardHat,
  consulting: MessagesSquare,
};

/** The sign of a company's industry, where it has given no logo. Decoration only: the words stand beside it. */
export function IndustryTile({ industry, large }: { industry: string | null; large?: boolean }) {
  const Sign = SIGNS[industry ?? ""] ?? Building2;
  return (
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-lg border border-border bg-surface-2 text-fg ${large ? "size-14" : "size-10"}`}
    >
      <Sign className={large ? "size-7" : "size-5"} />
    </span>
  );
}
