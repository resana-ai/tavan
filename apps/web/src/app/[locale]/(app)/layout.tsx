import { io } from "next/cache";
import { LoadingScreen } from "@resana/ui/loading";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { Brand } from "@/components/brand";
import { Shell } from "@/components/shell";
import { hiringCopilot } from "@/lib/copilot";
import { getMe } from "@/lib/session";

async function SignedIn({ children }: { children: ReactNode }) {
  // Resolve Core credentials and per-request IDs within the authenticated request.
  await io();
  const me = await getMe();
  if (!me) {
    const from = (await headers()).get("x-resana-return-to");
    const fallback = (await getLocale()) === "en" ? "/en/dashboard" : "/dashboard";
    redirect("/api/auth/login?returnTo=" + encodeURIComponent(from || fallback));
  }
  const org = me.orgs.find((o) => o.id === me.org_id);
  return (
    <Shell brand={<Brand org={org?.name} />} userName={me.name} can={me.can} ops={me.ops} copilot={hiringCopilot(me)}>
      {children}
    </Shell>
  );
}

export default async function AppLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("common");
  return (
    <Suspense fallback={<LoadingScreen label={t("loading")} />}>
      <SignedIn>{children}</SignedIn>
    </Suspense>
  );
}
