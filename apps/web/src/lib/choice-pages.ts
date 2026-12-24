type Choice = { id: string; title: string };
type ChoicePage = { items: Choice[]; next_cursor?: string | null };

/** Fetch only the labels and identifiers needed by the picker. A partially
 * loaded selector must not make an older record appear unavailable. */
export async function allChoices(read: (cursor?: string) => Promise<ChoicePage | null>): Promise<Choice[]> {
  const choices = new Map<string, Choice>();
  const seen = new Set<string>();
  let cursor: string | undefined;
  do {
    const page = await read(cursor);
    if (!page) return [];
    for (const { id, title } of page.items) choices.set(id, { id, title });
    cursor = page.next_cursor || undefined;
    if (cursor) {
      if (seen.has(cursor)) throw new Error("The list returned a repeated page cursor.");
      seen.add(cursor);
    }
  } while (cursor);
  return Array.from(choices.values());
}
