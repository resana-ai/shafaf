"use client";

import { IsoFigure, type IsoStep } from "@resana/ui/iso";
import { type Device, deviceScene } from "@resana/ui/iso/devices";
import { renderScene, VIEW } from "@resana/ui/iso/engine";
import {
  ArrowLeft,
  Briefcase,
  Building2,
  Calculator,
  ChartColumn,
  Coins,
  FileChartColumn,
  FilePlus2,
  Globe,
  PencilLine,
  Scale,
} from "lucide-react";
import { useLocale } from "next-intl";
import { useMemo } from "react";
import { Link } from "@/i18n/navigation";

type Text = readonly [en: string, fa: string];
interface Place {
  icon: IsoStep["icon"];
  device: Device;
  label: Text;
  description: Text;
}

/** The pages a picture can lead to, each drawn as its own device. */
export const destinations = {
  "/salaries": {
    icon: ChartColumn,
    device: "report",
    label: ["Salary data", "داده‌های حقوق"],
    description: ["See pay by role, city and experience.", "حقوق را بر اساس شغل، شهر و سابقه ببینید."],
  },
  "/companies": {
    icon: Building2,
    device: "campus",
    label: ["Companies", "شرکت‌ها"],
    description: ["Read what people say about working there.", "تجربهٔ کار در شرکت‌ها را بخوانید."],
  },
  "/calculator": {
    icon: Calculator,
    device: "calculator",
    label: ["Salary calculator", "ماشین‌حساب حقوق"],
    description: ["Calculate your monthly take-home pay.", "دریافتی خالص ماهانه را حساب کنید."],
  },
  "/salaries/remote": {
    icon: Globe,
    device: "network",
    label: ["Remote roles", "دورکاری"],
    description: ["Open Remote roles", "رفتن به دورکاری"],
  },
  "/salaries/compare": {
    icon: Scale,
    device: "compare",
    label: ["Compare pay", "مقایسهٔ حقوق"],
    description: ["Open Compare pay", "رفتن به مقایسهٔ حقوق"],
  },
  "/employer/benchmarks": {
    icon: FileChartColumn,
    device: "receipt",
    label: ["Salary reports", "گزارش‌های حقوق"],
    description: ["Open Salary reports", "رفتن به گزارش‌های حقوق"],
  },
  "/employer/benchmarks/new": {
    icon: FilePlus2,
    device: "workflow",
    label: ["New benchmark", "گزارش تازه"],
    description: ["Open New benchmark", "رفتن به گزارش تازه"],
  },
  "/employer": {
    icon: Briefcase,
    device: "people",
    label: ["Employer area", "پنل کارفرما"],
    description: ["Open Employer area", "رفتن به پنل کارفرما"],
  },
  "/me/contributions": {
    icon: Coins,
    device: "archive",
    label: ["My submissions", "مشارکت‌ها"],
    description: ["Review your submitted data.", "سابقهٔ داده‌های ارسالی خود را ببینید."],
  },
  "/contribute": {
    icon: PencilLine,
    device: "shield",
    label: ["Contribute", "ثبت تجربه"],
    description: ["Open Contribute", "رفتن به ثبت تجربه"],
  },
} as const satisfies Record<string, Place>;
export type Destination = keyof typeof destinations;

const HOME: readonly Destination[] = ["/salaries", "/calculator", "/companies"];
const PANEL: readonly Destination[] = ["/me/contributions", "/calculator"];
const placed = (places: readonly Destination[]) =>
  deviceScene(places.map((id) => ({ id, device: destinations[id].device })));

/** The pages of this section as a scene. Its pieces answer to the pointer; its buttons lead to the pages they show. */
export function ProductFigure({
  panel = false,
  links = panel ? PANEL : HOME,
}: {
  panel?: boolean;
  links?: readonly Destination[];
}) {
  const fa = useLocale() === "fa";
  const pick = (text: Text) => text[fa ? 1 : 0];
  const key = links.join();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- the pages, not the array around them, make the scene
  const scene = useMemo(() => placed(links), [key]);
  return (
    <IsoFigure
      scene={scene}
      size={panel ? "panel" : "hero"}
      label={fa ? "تصویر تعاملی" : "Interactive picture"}
      steps={links.map((href) => ({
        id: href,
        href,
        icon: destinations[href].icon,
        label: pick(destinations[href].label),
        description: pick(destinations[href].description),
      }))}
      renderLink={(step) => (
        <Link className="product-step" href={step.href as Destination}>
          <step.icon aria-hidden className="size-4" />
          {step.label}
          <ArrowLeft aria-hidden className="size-4 ltr:rotate-180" />
        </Link>
      )}
    />
  );
}

const still = renderScene(placed(HOME));

/** The same scene as a still picture. */
export function ProductScene({ className = "" }: { className?: string }) {
  return (
    <svg
      aria-hidden
      className={`iso-scene ${className}`}
      viewBox={`0 0 ${VIEW[0]} ${VIEW[1]}`}
      dangerouslySetInnerHTML={{ __html: still }}
    />
  );
}
