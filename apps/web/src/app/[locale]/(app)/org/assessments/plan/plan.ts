import type { Assessment, RoleTemplate, TestSummary } from "@/lib/types";

export type Test = Pick<
  TestSummary,
  | "id"
  | "slug"
  | "skill_id"
  | "title_fa"
  | "title_en"
  | "duration_min"
  | "question_count"
  | "level"
  | "has_coding"
  | "version"
>;
export interface Reference {
  key: string;
  kind: "role" | "assessment" | "job";
  title: string;
  ids: string[];
  skills: string[];
  missing: number;
  originalMinutes?: number;
}

export function referenceRows(
  tests: Test[],
  roles: RoleTemplate[],
  assessments: Assessment[],
  fa: boolean,
): Reference[] {
  const byId = new Map(tests.map((t) => [t.id, t]));
  const bySlug = new Map(tests.map((t) => [t.slug, t]));
  const roleRows = roles.map((role) => {
    const ids = role.components
      .map((c) => byId.get(c.test_id) ?? bySlug.get(c.slug))
      .flatMap((test) => (test ? [test.id] : []));
    return {
      key: role.id,
      kind: "role" as const,
      title: (fa ? role.title_fa : role.title_en) || role.title_fa,
      ids,
      skills: [
        ...new Set([
          ...role.skill_ids.map((skill) => bySlug.get(skill)?.skill_id ?? skill),
          ...ids.map((id) => byId.get(id)!.skill_id),
        ]),
      ],
      missing: role.components.length - ids.length,
    };
  });
  const saved = assessments.map((a) => {
    const ids = a.components.flatMap((c) =>
      c.kind === "library" && c.test_id && byId.has(c.test_id) ? [c.test_id] : [],
    );
    return {
      key: a.id,
      kind: "assessment" as const,
      title: a.title,
      ids,
      originalMinutes: a.total_minutes,
      skills: [...new Set(a.components.flatMap((c) => (c.skill_id ? [c.skill_id] : [])))],
      missing: a.components.length - ids.length,
    };
  });
  return [...roleRows, ...saved];
}

export function metrics(plan: Test[], skills: string[]) {
  const covered = new Set(plan.map((t) => t.skill_id));
  return {
    minutes: plan.reduce((s, t) => s + t.duration_min, 0),
    questions: plan.reduce((s, t) => s + t.question_count, 0),
    coding: plan.filter((t) => t.has_coding).length,
    gaps: skills.filter((s) => !covered.has(s)),
  };
}

/** One test per target skill. Maximise coverage, then preserve reference tests, then minimise time. */
export function recommend(tests: Test[], ref: Reference, budget: number, limit: number): Test[] {
  if (!Number.isInteger(budget) || budget < 5 || budget > 180 || !Number.isInteger(limit) || limit < 1 || limit > 10)
    return [];
  type Option = { plan: Test[]; preferred: number; minutes: number };
  const better = (a: Option, b: Option) =>
    a.plan.length !== b.plan.length
      ? a.plan.length > b.plan.length
      : a.preferred !== b.preferred
        ? a.preferred > b.preferred
        : a.minutes < b.minutes;
  const empty: Option = { plan: [], preferred: 0, minutes: 0 };
  let states = new Map<number, Option>([[0, empty]]);
  for (const skill of new Set(ref.skills)) {
    const next = new Map(states);
    for (const t of tests.filter((t) => t.skill_id === skill)) {
      for (const prior of states.values()) {
        const minutes = prior.minutes + t.duration_min;
        if (minutes > budget || prior.plan.length >= limit) continue;
        const candidate = {
          plan: [...prior.plan, t],
          minutes,
          preferred: prior.preferred + Number(ref.ids.includes(t.id)),
        };
        const key = candidate.plan.length * 181 + minutes;
        const existing = next.get(key);
        if (!existing || better(candidate, existing)) next.set(key, candidate);
      }
    }
    states = next;
  }
  return [...states.values()].reduce((best, current) => (better(current, best) ? current : best), empty).plan;
}
