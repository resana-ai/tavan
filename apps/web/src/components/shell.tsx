"use client";

import { CopilotTasks } from "./copilot-tasks";

import type { copilotContext } from "@/lib/copilot";
import { assistantHeader } from "@/lib/assistant-header";
import { FeatureMenu } from "@/components/feature-menu";
import { AppShell, type NavSection } from "@resana/ui/app-shell";
import { Avatar } from "@resana/ui/avatar";
import { initials } from "@resana/ui/format";
import { Button } from "@resana/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@resana/ui/dropdown-menu";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ThemeToggle } from "@resana/ui/theme";
import {
  Award,
  BookOpenCheck,
  ClipboardList,
  FileQuestion,
  Fingerprint,
  Flag,
  Gauge,
  KeyRound,
  LayoutDashboard,
  Library,
  ListChecks,
  LogOut,
  Accessibility,
  Receipt,
  TrendingUp,
  Users,
  Webhook,
  Wrench,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ComponentProps, ReactNode } from "react";
import { CommandField, CommandPalette } from "@/components/command-palette";
import { Link, usePathname, useRouter } from "@/i18n/navigation";

function ShellLink({ href, ...props }: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  return <Link href={href as ComponentProps<typeof Link>["href"]} {...props} />;
}

/** Candidate pages for everyone; employer pages by what the person may do in the active organisation; the team's tools for Tavan staff. */
export function Shell({
  brand,
  userName,
  can = {},
  ops = false,
  copilot = null,
  children,
}: {
  brand: ReactNode;
  userName: string;
  can?: { admin?: boolean; recruiter?: boolean; results?: boolean; author?: boolean; reviewer?: boolean };
  ops?: boolean;
  /** Core v2's Copilot page (`/copilot`, an OIDC client of Core): the top bar and the command menu link to it. */
  copilot?: ReturnType<typeof copilotContext>;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const locale = useLocale();
  const pathname = usePathname();
  const router = useRouter();
  const nav: NavSection[] = [
    {
      items: [
        { href: "/dashboard", label: t("dashboard"), icon: <LayoutDashboard /> },
        { href: "/tests", label: t("tests"), icon: <Library /> },
        { href: "/me/attempts", label: t("attempts"), icon: <ListChecks /> },
        { href: "/me/progress", label: t("progress"), icon: <TrendingUp /> },
        { href: "/me/badges", label: t("badges"), icon: <Award /> },
        { href: "/me/settings", label: t("settings"), icon: <Gauge /> },
      ],
    },
    ...(can.recruiter || can.author || can.reviewer || can.admin
      ? [
          {
            title: t("employer"),
            items: [
              ...(can.recruiter
                ? [{ href: "/org/assessments", label: t("assessments"), icon: <ClipboardList /> }]
                : []),
              ...(can.author ? [{ href: "/org/items", label: t("items"), icon: <FileQuestion /> }] : []),
              ...(can.reviewer ? [{ href: "/org/review", label: t("review"), icon: <BookOpenCheck /> }] : []),
              ...(can.admin
                ? [
                    { href: "/org/settings/members", label: t("members"), icon: <Users /> },
                    { href: "/org/settings/api-keys", label: t("apiKeys"), icon: <KeyRound /> },
                    { href: "/org/settings/webhooks", label: t("webhooks"), icon: <Webhook /> },
                    { href: "/org/settings/billing", label: t("billing"), icon: <Receipt /> },
                  ]
                : []),
            ],
          },
        ]
      : []),
    ...(ops
      ? [
          {
            title: t("ops"),
            items: [
              { href: "/studio", label: t("studio"), icon: <Wrench /> },
              { href: "/ops/integrity", label: t("integrity"), icon: <Fingerprint /> },
              { href: "/ops/accommodations", label: t("accommodations"), icon: <Accessibility /> },
              { href: "/ops/item-reports", label: t("itemReports"), icon: <Flag /> },
            ],
          },
        ]
      : []),
  ];
  const pages = nav.flatMap((section) => section.items.map((item) => ({ href: item.href, label: item.label })));
  return (
    <>
      <AppShell
        brand={brand}
        nav={nav}
        pathname={pathname}
        linkComponent={ShellLink}
        navLabel={t("navigation")}
        topbarStart={<CommandField locale={locale} copilot={Boolean(copilot)} product="tavan" pathname={pathname} />}
        copilot={assistantHeader(copilot, locale)}
        banner={<CopilotTasks locale={locale} context={copilot} />}
        topbarEnd={
          <>
            <CommandField locale={locale} copilot={Boolean(copilot)} compact />
            <FeatureMenu />
            <LocaleSwitcher
              options={[
                { locale: "fa", href: pathname === "/" ? "/" : pathname },
                { locale: "en", href: `/en${pathname === "/" ? "" : pathname}` },
              ]}
            />
            <ThemeToggle />
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label={`${t("account")} · ${initials(userName)}`}>
                  <Avatar name={userName} size="sm" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent>
                <DropdownMenuLabel>{userName}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <form action="/api/auth/logout" method="post">
                  <DropdownMenuItem asChild>
                    <button type="submit" className="w-full">
                      <LogOut /> {t("signOut")}
                    </button>
                  </DropdownMenuItem>
                </form>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      >
        {children}
      </AppShell>
      <CommandPalette
        url={copilot?.url ?? null}
        org={copilot?.org ?? null}
        product="tavan"
        pathname={pathname}
        locale={locale}
        links={pages}
        onNavigate={(href) => router.push(href as Parameters<typeof router.push>[0])}
      />
    </>
  );
}
