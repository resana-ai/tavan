/** Shapes of tavan-api's answers that its OpenAPI leaves as plain objects (read by the pages). */

export interface Me {
  id: string;
  name: string;
  locale: string;
  org_id: string | null;
  orgs: { id: string; name: string; role: string }[];
  roles: string[];
  product_roles: string[];
  ops: boolean;
  can: { admin?: boolean; recruiter?: boolean; results?: boolean; author?: boolean; reviewer?: boolean };
}

export interface TestSummary {
  id: string;
  slug: string;
  skill_id: string;
  level: "basic" | "intermediate" | "advanced";
  title_fa: string;
  title_en: string;
  summary_fa: string;
  summary_en: string;
  languages: string[];
  category: string;
  has_coding: boolean;
  /** It has code and running code is not switched on in this deployment. */
  code_off?: boolean;
  duration_min: number;
  question_count: number;
  price_irr: number;
  price_display: string;
  validity_months: number;
  is_new: boolean;
  version: number;
}

export interface SectionInfo {
  id: string;
  title_fa: string;
  title_en: string;
  skill_id: string;
  question_count: number;
  minutes: number | null;
  coding: boolean;
  calculator: boolean;
}

export interface TestDetail extends TestSummary {
  sections: SectionInfo[];
  signals: string[];
  ai_policy: string;
  level_meaning: Record<string, string>;
  cut_score: number;
  cut_basis: "panel" | "start";
  cut_note_fa: string;
  cut_note_en: string;
  not_official: string;
  not_official_en: string;
}

export interface SampleQuestion {
  type: string;
  body_md: string;
  options: { id: string; text_md: string }[];
  note: string;
}

export interface RoleTemplate {
  id: string;
  title_fa: string;
  title_en: string;
  skill_ids: string[];
  components: { slug: string; test_id: string }[];
}

export interface AttemptRow {
  id: string;
  mode: "practice" | "employer" | "badge_exam";
  status: string;
  test_id: string | null;
  title: string;
  started_at: string;
  submitted_at: string | null;
  scaled: number | null;
  level: string | null;
  provisional: boolean;
}

export interface Entitlements {
  plus: boolean;
  practice: { allowance: number; used: number; remaining: number; resets_at: string };
  exam_credits: { id: string; test_id: string; source: string; expires_at: string }[];
}

export interface AttemptResult {
  status: string;
  provisional?: boolean;
  official?: boolean;
  scaled?: number | null;
  interval?: number[] | null;
  level?: string | null;
  passed?: boolean | null;
  sections?: { id?: string; name?: string; scaled: number | null; level?: string | null; text?: string | null }[];
  calibrated?: boolean | null;
  cut_basis?: string | null;
  cut_note_fa?: string | null;
  cut_note_en?: string | null;
  integrity_level?: string | null;
  human_review_pending?: boolean;
  message?: string | null;
  practice?: { items: { item_id: string; correct: number | null }[]; total: number; answered: number } | null;
  feedback?: string | null;
}

export interface Progress {
  points: {
    attempt_id: string;
    test_id: string;
    date: string;
    jalali: string;
    scaled: number;
    sections: Record<string, number>;
  }[];
  weak_areas: { section: string; average: number }[];
  next: { section: string; hint: string } | null;
}

export interface SectionBundle {
  section: { index: number; id: string; title: string; item_count: number };
  items: {
    id: string;
    n: number;
    type: string;
    body_md: string;
    options: { id: string; text_md: string }[];
    points: number;
  }[];
  saved: Record<string, { answer?: unknown; code?: string; version: number }>;
}

export interface ItemFeedback {
  item_id: string;
  correct: number | null;
  key?: { correct?: string[] };
  explanation_md?: string | null;
  ai_feedback?: string | null;
  ai_label?: string | null;
}

export interface BadgeRow {
  id: string;
  name_fa: string;
  name_en: string;
  level: string;
  issued_at: string;
  expires_at: string;
  status: string;
  visibility: "public" | "link" | "private";
  verify_url: string;
  test_slug?: string | null;
}

export interface Component {
  id: string;
  kind: "library" | "custom" | "coding" | "items" | "code";
  test_version?: number;
  title: string;
  title_en?: string;
  minutes: number;
  weight: number;
  test_id?: string;
  skill_id?: string;
  has_coding?: boolean;
  expectation?: number | null;
}

export interface PublicationReview {
  key: string;
  ready: boolean;
  rows: {
    component_id: string;
    id: string;
    kind: "item" | "library" | "removed";
    previous: number | null;
    version: number | null;
    ready: boolean;
  }[];
}

export interface Assessment {
  publication_review?: PublicationReview;
  id: string;
  title: string;
  status: "draft" | "active" | "archived";
  code_off?: boolean;
  components: Component[];
  settings: {
    deadline_days: number;
    randomize: boolean;
    ai_policy: string;
    accept_badges: string[];
    reminders: { before_deadline_hours: number | null; after_invite_hours: number | null };
  };
  total_minutes: number;
  skills: string[];
  published_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  counts?: Record<string, number>;
}

export interface Invitation {
  delivery?: { state: "queued" | "failed" | "delivered"; reminder: boolean };
  id: string;
  assessment_id: string;
  status: string;
  channel: string;
  external_ref: string | null;
  deadline_at: string;
  sent_at: string | null;
  opened_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  resend_count: number;
  reminders_sent: number;
  consented: boolean;
  candidate?: { name: string; email: string | null; phone: string | null };
  link?: string;
}

export interface ResultRow {
  attempt_id: string;
  invitation_id: string;
  external_ref: string | null;
  candidate: string;
  status: string;
  scaled: number | null;
  interval: number[] | null;
  calibrated: boolean | null;
  sections: { id: string; title: string; scaled: number | null; sem?: number; below_expectation?: boolean }[];
  integrity: string | null;
  integrity_label: string | null;
  human_review_pending: boolean;
  provisional: boolean;
  /** Code that the judge has not run yet: it is in no score. */
  code_pending?: boolean;
  time_spent_s: number | null;
  extra_time: string | null;
  completed_at: string | null;
  revision: number | null;
}

export interface Report extends ResultRow {
  own_questions: { item_id: string; body_md: string; answer: unknown; code?: string; correct?: number | null }[];
  evidence: unknown;
  dates: { jalali: string; gregorian: string };
  assessment_id: string;
  assessment_title: string;
  level: string | null;
  report_url: string;
}

export interface Stats {
  invited: number;
  started: number;
  completed: number;
  start_rate: number;
  completion_rate: number;
  avg_time_s: number | null;
  score_distribution: number[];
  attempts: number;
}

export interface PublicLink {
  id: string;
  url: string;
  status: string;
  max_attempts: number | null;
  used_count?: number;
  expires_at: string | null;
  label?: string | null;
}

export interface ReviewTask {
  id: string;
  kind: "essay_grade" | "integrity" | "appeal" | "item_review" | "accommodation" | "item_report";
  subject_id: string;
  assignee_id: string | null;
  due_at: string | null;
  status: string;
  outcome: unknown;
  title?: string;
  tenant_id?: string | null;
  [extra: string]: unknown;
}

export interface OrgItem {
  id: string;
  version: number;
  type: string;
  status: string;
  origin: string;
  lang: string;
  body_md: string;
  skill_ids: string[];
  options?: { id: string; text_md: string; correct?: boolean }[];
  created_by?: string;
  reviewed_by?: string | null;
  updated_at?: string;
}
