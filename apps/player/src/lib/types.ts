/** What the exam screens read from tavan-api (the answer key and hidden tests are never part of it). */
export interface SectionInfo {
  index: number;
  id: string;
  title: string;
  item_count: number;
  minutes: number | null;
  timed: boolean;
  calculator: boolean;
  coding: boolean;
  closed: boolean;
  closes_at: string | null;
}

export interface AttemptView {
  id: string;
  mode: string;
  status: string;
  title: string;
  locale: string;
  started_at: string;
  submitted_at?: string | null;
  deadline_at: string | null;
  server_time: string;
  time_remaining_s: number | null;
  disconnect_credit_s?: number;
  extra_time_pct?: number;
  sections: SectionInfo[];
  tools?: { calculator?: boolean };
  ai_policy?: string;
  signals?: string[];
  answered?: number;
  total_items?: number;
  marked?: string[];
  feedback_mode?: string;
  simulate?: boolean;
  low_bandwidth?: boolean;
  version: number;
  run_limit?: number;
  runs_used?: number;
}

export interface CodingSpec {
  languages: string[];
  starter_code: Record<string, string>;
  sample_tests: { id: string; input: string; expected: string }[];
  limits?: { time_ms: number; memory_mb: number };
  sql_schema?: string | null;
}

export interface Item {
  id: string;
  version: number;
  n: number;
  type: "mcq_single" | "mcq_multi" | "numeric" | "short" | "essay" | "code" | "sql";
  body_md: string;
  options: { id: string; text_md: string }[];
  attachments: unknown[];
  alt_text: string | null;
  points: number;
  title: string;
  coding: CodingSpec | null;
  calculator: boolean;
}

export interface SavedAnswer {
  answer: unknown;
  code: string | null;
  language: string | null;
  codes: Record<string, string>;
  version: number;
  marked: boolean;
}

export interface SectionBundle {
  section: SectionInfo;
  items: Item[];
  saved: Record<string, SavedAnswer>;
  bundle_bytes?: number;
  version: number;
}

export interface Heartbeat {
  time_remaining_s: number | null;
  disconnect_credit_s: number;
  server_time: string;
  status: string;
  warnings?: number[];
  sandbox_available?: boolean;
  /** Never on in this deployment: no pause, the time goes on. */
  code_runs_off?: boolean;
}

export interface RunCase {
  id: string;
  verdict: string;
  time_ms?: number;
  memory_kb?: number;
  stdout?: string;
  stderr?: string;
  expected?: string;
  reason?: string | null;
}

/** A sample run as the API reports it (hidden tests are never part of a candidate's run). */
export interface RunResult {
  id?: string;
  run_id?: string;
  status: string;
  verdict?: string;
  cases?: RunCase[];
  compile_output?: string | null;
  error?: string | null;
}

export const NUMERIC = /^-?\d+([.,٫]\d+)?$/;
