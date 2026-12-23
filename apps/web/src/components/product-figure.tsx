"use client";

import { IsoFigure, type IsoStep } from "@resana/ui/iso";
import { type Device, deviceScene } from "@resana/ui/iso/devices";
import { renderScene, VIEW } from "@resana/ui/iso/engine";
import {
  ArrowLeft,
  Award,
  ClipboardCheck,
  CodeXml,
  FilePlus2,
  History,
  Library,
  ListChecks,
  Scale,
  TrendingUp,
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
  "/org/assessments": {
    icon: ClipboardCheck,
    device: "workflow",
    label: ["Assessments", "ارزیابی‌ها"],
    description: ["Open Assessments", "رفتن به ارزیابی‌ها"],
  },
  "/org/assessments/plan": {
    icon: Scale,
    device: "balance",
    label: ["Compare plans", "مقایسه طرح‌ها"],
    description: ["Open Compare plans", "رفتن به مقایسه طرح‌ها"],
  },
  "/org/assessments/new": {
    icon: FilePlus2,
    device: "journal",
    label: ["New assessment", "ارزیابی تازه"],
    description: ["Open New assessment", "رفتن به ارزیابی تازه"],
  },
  "/org/items": {
    icon: Library,
    device: "archive",
    label: ["Question bank", "بانک پرسش"],
    description: ["Open Question bank", "رفتن به بانک پرسش"],
  },
  "/org/review": {
    icon: ListChecks,
    device: "approval",
    label: ["Review queue", "صف بررسی"],
    description: ["Open Review queue", "رفتن به صف بررسی"],
  },
  "/tests": {
    icon: CodeXml,
    device: "terminal",
    label: ["Find tests", "فهرست آزمون‌ها"],
    description: ["Choose a test by skill.", "آزمون را بر اساس مهارت انتخاب کنید."],
  },
  "/me/attempts": {
    icon: History,
    device: "cardfile",
    label: ["Attempts", "تلاش‌های من"],
    description: ["Open Attempts", "رفتن به تلاش‌های من"],
  },
  "/me/badges": {
    icon: Award,
    device: "certificate",
    label: ["Badges", "نشان‌های من"],
    description: ["Review the skill badges you have earned.", "نشان‌های مهارتی خود را ببینید."],
  },
  "/me/progress": {
    icon: TrendingUp,
    device: "report",
    label: ["Progress", "روند پیشرفت"],
    description: ["See how your results change.", "تغییر نتیجه‌هایتان را ببینید."],
  },
} as const satisfies Record<string, Place>;
export type Destination = keyof typeof destinations;

const HOME: readonly Destination[] = ["/tests", "/me/badges", "/me/progress"];
const PANEL: readonly Destination[] = ["/tests", "/me/badges"];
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
