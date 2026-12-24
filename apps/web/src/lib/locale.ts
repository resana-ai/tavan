/** The Persian or English variant of a bilingual API field (`title_fa` / `title_en`). */
export function pick<T extends Record<string, unknown>>(locale: string, row: T, field: string): string {
  const key = `${field}_${locale === "en" ? "en" : "fa"}`;
  const fallback = `${field}_${locale === "en" ? "fa" : "en"}`;
  return String(row[key] ?? row[fallback] ?? "");
}

/** Where to send the browser to continue an attempt in tavan-player; the token rides in the fragment so no server logs it. */
export function launchUrl(
  started: { attempt: { id: string; locale?: string }; token: string; player_url: string },
  device: string,
): string {
  const hash = new URLSearchParams({ a: started.attempt.id, t: started.token, d: device });
  const url = new URL(started.player_url);
  if (started.attempt.locale === "en" && !/\/en\/launch\/?$/.test(url.pathname)) {
    url.pathname = url.pathname.replace(/\/launch\/?$/, "/en/launch");
  }
  url.hash = hash.toString();
  return url.href;
}

export function practiceAnswer(
  locale: string,
  raw: unknown,
  options: { id: string; text_md: string }[],
): string | null {
  if (!raw || typeof raw !== "object") return null;
  const answer = raw as { choice_ids?: unknown; text?: unknown; value?: unknown; number?: unknown };
  if (Array.isArray(answer.choice_ids)) {
    const selected = answer.choice_ids.flatMap((id) => {
      const option = options.find((item) => item.id === id);
      return option ? [option.text_md] : [];
    });
    return selected.join(locale === "en" ? ", " : "، ") || null;
  }
  const value = answer.text ?? answer.value ?? answer.number;
  return typeof value === "number" || typeof value === "string" ? String(value).trim() || null : null;
}
