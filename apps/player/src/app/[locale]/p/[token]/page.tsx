import { setRequestLocale } from "next-intl/server";
import { hasUser } from "@/lib/server";
import { PublicForm } from "./public-form";

export default async function PublicLinkPage({ params }: { params: Promise<{ locale: string; token: string }> }) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  return (
    <main id="main" className="mx-auto flex max-w-md flex-col gap-4 px-4 py-12">
      <PublicForm token={token} signedIn={await hasUser()} />
    </main>
  );
}
