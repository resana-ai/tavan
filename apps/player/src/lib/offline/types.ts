/** What the player keeps on the device so a dropped connection never costs an answer (spec §3 "ذخیره", §4 player). */

export interface AnswerBody {
  answer?: unknown;
  code?: string | null;
  language?: string | null;
  codes?: Record<string, string> | null;
}

export interface LocalAnswer {
  /** `${attemptId}:${itemId}` */
  key: string;
  attemptId: string;
  itemId: string;
  section: number;
  body: AnswerBody;
  /** The version the server last confirmed for this answer (the `If-Match` of the next save). */
  version: number;
  /** Increases on every local edit, so a save that finishes while the person kept typing leaves the answer dirty. */
  seq: number;
  dirty: boolean;
  clientSavedAt: string;
  /** Set when the server refused the answer for good (not a network problem); it stays visible, never silently dropped. */
  rejected?: string;
}

export type OpKind = "mark" | "unmark" | "signal" | "close" | "report";

export interface Op {
  id?: number;
  attemptId: string;
  kind: OpKind;
  method: "PUT" | "DELETE" | "POST";
  path: string;
  body?: unknown;
  createdAt: string;
}

export interface Store {
  getAnswer(key: string): Promise<LocalAnswer | undefined>;
  putAnswer(answer: LocalAnswer): Promise<void>;
  answers(attemptId: string): Promise<LocalAnswer[]>;
  addOp(op: Omit<Op, "id">): Promise<void>;
  ops(attemptId: string): Promise<Op[]>;
  deleteOp(id: number): Promise<void>;
  putBundle(attemptId: string, section: number, bundle: unknown): Promise<void>;
  getBundle<T>(attemptId: string, section: number): Promise<T | undefined>;
  putMeta(attemptId: string, name: string, value: unknown): Promise<void>;
  getMeta<T>(attemptId: string, name: string): Promise<T | undefined>;
  clear(attemptId: string): Promise<void>;
}

export interface NetResponse {
  status: number;
  json: unknown;
  retryAfter?: number;
}

export interface NetRequest {
  method: string;
  path: string;
  body?: unknown;
  headers?: Record<string, string>;
}

/** Sends one request; rejects only when the network itself failed (offline, DNS, reset). */
export type Net = (request: NetRequest) => Promise<NetResponse>;

export type SyncStatus = "saved" | "queued" | "offline" | "locked" | "closed" | "rejected";

export interface SyncState {
  status: SyncStatus;
  pending: number;
  /** Seconds since the connection dropped, or null while online. */
  offlineSince: number | null;
  lastError?: string;
}
