"use client";

import { useTranslations } from "next-intl";
import { ActionButton } from "@/components/action-form";
import { applyCalibration } from "./actions";

export function CalibrationButtons({ id }: { id: string }) {
  const t = useTranslations("ops.studio");
  return (
    <span className="flex gap-1">
      <ActionButton size="sm" action={applyCalibration} fields={{ id, action: "apply" }}>
        {t("apply")}
      </ActionButton>
      <ActionButton size="sm" variant="outline" action={applyCalibration} fields={{ id, action: "reject" }}>
        {t("rejectProposal")}
      </ActionButton>
    </span>
  );
}
