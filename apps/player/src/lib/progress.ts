import type { LocalAnswer } from "./offline/types";
import type { SavedAnswer, SectionBundle } from "./types";

/** The review and the question must display the same revision, including an explicit clear. */
export function currentAnswer(remote?: SavedAnswer, local?: LocalAnswer): Partial<SavedAnswer> {
  if (!local || (!local.dirty && !local.rejected && local.version <= (remote?.version ?? 0))) return remote ?? {};
  return { ...local.body, codes: local.body.codes ?? {}, version: local.version };
}

export function answered(value: Partial<SavedAnswer>): boolean {
  const content = value.answer as { choice_ids?: string[]; text?: string; value?: string | number } | null;
  return Boolean(
    value.code?.trim() || content?.choice_ids?.length || content?.text?.trim() || String(content?.value ?? "").trim(),
  );
}

export function savedQuestions(bundles: SectionBundle[]): Set<string> {
  return new Set(
    bundles.flatMap((bundle) =>
      bundle.items.filter((item) => answered(bundle.saved[item.id] ?? {})).map((item) => item.id),
    ),
  );
}
