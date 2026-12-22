"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CopyButton } from "@resana/ui/copy-button";
import { NativeSelect } from "@resana/ui/select";
import { Download, ExternalLink, Share2, RefreshCw, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { ActionButton } from "@/components/action-form";
import { Status } from "@/components/status";
import { linkedinUrl, removeBadge, renewBadge, setVisibility } from "./actions";
import { toast } from "@resana/ui/toast";

export interface BadgeView {
  id: string;
  name_fa: string;
  name_en: string;
  level: string;
  status: string;
  visibility: string;
  verify_url: string;
  issued: string;
  expires: string;
}

/** One badge of the wallet: visibility, the public link with its QR, LinkedIn, the image, renewal and removal. */
export function BadgeCard({ badge }: { badge: BadgeView }) {
  const t = useTranslations("badges");
  const locale = useLocale();
  const [visibility, setValue] = useState(badge.visibility);
  const [, start] = useTransition();
  const change = (value: string) => {
    setValue(value);
    start(async () => {
      const form = new FormData();
      form.set("id", badge.id);
      form.set("visibility", value);
      const result = await setVisibility(form);
      toast(result.ok ? { title: t("saved"), tone: "success" } : { title: result.error.title, tone: "danger" });
    });
  };
  const active = badge.status === "active";
  return (
    <Card>
      <CardHeader>
        <div className="flex items-start justify-between gap-2">
          <CardTitle>{locale === "en" ? badge.name_en : badge.name_fa}</CardTitle>
          <Status value={badge.status} />
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <Badge tone="product">{badge.level}</Badge>
          <span className="text-muted">
            {t("issued", { date: badge.issued })} · {t("expires", { date: badge.expires })}
          </span>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex gap-4">
          {/* the QR is the API's own SVG of the verification link, drawn by the server */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={`/api/badges/${badge.id}/qr`}
            alt={`${t("qr")} — ${badge.verify_url}`}
            width={96}
            height={96}
            className="size-24 rounded-md border border-line bg-white p-1"
          />
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <label className="text-sm font-medium" htmlFor={`vis-${badge.id}`}>
              {t("visibility")}
            </label>
            <NativeSelect
              id={`vis-${badge.id}`}
              value={visibility}
              disabled={!active}
              onChange={(e) => change(e.target.value)}
            >
              {["public", "link", "private"].map((v) => (
                <option key={v} value={v}>
                  {t(`visibilityOptions.${v}`)}
                </option>
              ))}
            </NativeSelect>
            <p className="text-xs text-muted">{t("visibilityHint")}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline" size="sm">
            <a href={badge.verify_url} target="_blank" rel="noreferrer">
              <ExternalLink aria-hidden />
              {t("verify")}
            </a>
          </Button>
          <CopyButton text={badge.verify_url} label={t("copyLink")} />
          {active ? (
            <>
              <ActionButton
                variant="outline"
                size="sm"
                action={async (form) => {
                  const r = await linkedinUrl(form);
                  if (r.ok && r.data) window.open(r.data.url, "_blank", "noopener");
                  return r;
                }}
                fields={{ id: badge.id }}
              >
                <Share2 aria-hidden />
                {t("linkedin")}
              </ActionButton>
              <Button asChild variant="outline" size="sm">
                <a href={`/api/badges/${badge.id}/image`}>
                  <Download aria-hidden />
                  {t("image")}
                </a>
              </Button>
              <ActionButton variant="outline" size="sm" action={renewBadge} fields={{ id: badge.id }}>
                <RefreshCw aria-hidden />
                {t("renew")}
              </ActionButton>
            </>
          ) : null}
          <ActionButton
            variant="ghost"
            size="sm"
            action={removeBadge}
            fields={{ id: badge.id }}
            success={t("removed")}
            confirm={{
              title: t("removeConfirmTitle"),
              description: t("removeConfirmBody"),
              label: t("remove"),
              tone: "danger",
            }}
          >
            <Trash2 aria-hidden />
            {t("remove")}
          </ActionButton>
        </div>
      </CardContent>
    </Card>
  );
}
