"use server";

import { cookies } from "next/headers";
import { ATTEMPT_COOKIE_PREFIX, DEVICE_COOKIE_PREFIX } from "./constants";
import { env } from "./env";
import { latin } from "./form";
import { api, type Problem } from "./server";

export type StartResult =
  | { ok: true; attemptId: string }
  | { ok: false; status: number; code?: string; title?: string; captchaRequired?: boolean };

interface Started {
  attempt: { id: string };
  token: string;
}

/** Keep the attempt token and this browser's device id in httpOnly cookies of this attempt. */
async function keep(started: Started, device: string): Promise<void> {
  const jar = await cookies();
  const exp = Number(
    JSON.parse(Buffer.from(started.token.split(".")[1] ?? "", "base64url").toString("utf8") || "{}").exp ?? 0,
  );
  const maxAge = Math.max(60, Math.min(exp - Math.floor(Date.now() / 1000), 9 * 86400));
  const options = {
    httpOnly: true,
    secure: env().APP_URL.startsWith("https://"),
    sameSite: "lax" as const,
    path: "/",
    maxAge,
  };
  jar.set(`${ATTEMPT_COOKIE_PREFIX}${started.attempt.id}`, started.token, options);
  jar.set(`${DEVICE_COOKIE_PREFIX}${started.attempt.id}`, device, options);
}

function failure(status: number, problem?: Problem): StartResult {
  return {
    ok: false,
    status,
    code: problem?.code,
    title: problem?.title,
    captchaRequired: problem?.captcha_required === true,
  };
}

function newDevice(): string {
  return crypto.randomUUID();
}

/** Consent to share the result with the organisation (a grant in Core), then start the attempt. */
export async function startFromInvitation(
  token: string,
  locale: string,
  shareResult: boolean,
  lowBandwidth: boolean,
): Promise<StartResult> {
  if (!/^[A-Za-z0-9]{20,64}$/.test(token)) return failure(404);
  const consent = await api<unknown>("POST", `/v1/invitations/${token}/consent`, {
    user: true,
    body: { share_result: shareResult },
  });
  if (!consent.ok) return failure(consent.status, consent.problem);
  const device = newDevice();
  const result = await api<Started>("POST", `/v1/invitations/${token}/attempts`, {
    user: true,
    device,
    body: { locale: locale === "en" ? "en" : "fa", low_bandwidth: lowBandwidth },
  });
  if (!result.ok || !result.data) return failure(result.status, result.problem);
  await keep(result.data, device);
  return { ok: true, attemptId: result.data.attempt.id };
}

export async function startFromPublicLink(
  token: string,
  input: {
    locale: string;
    name: string;
    phone: string;
    otpId: string;
    code: string;
    shareResult: boolean;
    captchaToken?: string;
    captchaAnswer?: string;
  },
): Promise<StartResult> {
  if (!/^[A-Za-z0-9]{20,64}$/.test(token)) return failure(404);
  const device = newDevice();
  const result = await api<Started>("POST", `/v1/public-links/${token}/attempts`, {
    user: true,
    device,
    body: {
      name: input.name.trim() || null,
      phone: latin(input.phone) || null,
      otp_id: input.otpId || null,
      code: latin(input.code) || null,
      share_result: input.shareResult,
      captcha_token: input.captchaToken ?? null,
      captcha_answer: input.captchaAnswer ? latin(input.captchaAnswer) : null,
      locale: input.locale === "en" ? "en" : "fa",
    },
  });
  if (!result.ok || !result.data) return failure(result.status, result.problem);
  await keep(result.data, device);
  return { ok: true, attemptId: result.data.attempt.id };
}

export async function sendPublicOtp(
  token: string,
  phone: string,
): Promise<{ ok: boolean; otpId?: string; status: number; title?: string }> {
  if (!/^[A-Za-z0-9]{20,64}$/.test(token)) return { ok: false, status: 404 };
  const result = await api<{ otp_id?: string; id?: string }>("POST", `/v1/public-links/${token}/otp`, {
    body: { phone: latin(phone) },
  });
  return {
    ok: result.ok,
    status: result.status,
    otpId: result.data?.otp_id ?? result.data?.id,
    title: result.problem?.title,
  };
}

export async function loadChallenge(token: string): Promise<{ question: string; token: string } | null> {
  if (!/^[A-Za-z0-9]{20,64}$/.test(token)) return null;
  const result = await api<{ question: string; token: string }>("GET", `/v1/public-links/${token}/captcha`);
  const challenge = result.data;
  return result.ok && challenge?.question && challenge.token ? challenge : null;
}

/** Continue an attempt on this device with the one-time code made on the other one. */
export async function resumeWithCode(attemptId: string, code: string): Promise<StartResult> {
  const device = newDevice();
  const result = await api<Started>("POST", "/v1/attempts/resume", {
    device,
    body: { attempt_id: attemptId.trim(), code: latin(code) },
  });
  if (!result.ok || !result.data) return failure(result.status, result.problem);
  await keep(result.data, device);
  return { ok: true, attemptId: result.data.attempt.id };
}

export async function withdrawInvitation(token: string): Promise<boolean> {
  return (await api<unknown>("POST", `/v1/invitations/${token}/withdraw`, { user: true, body: {} })).ok;
}

export async function requestExtension(token: string, reason: string): Promise<boolean> {
  return (
    await api<unknown>("POST", `/v1/invitations/${token}/extension-requests`, { user: true, body: { reason, days: 3 } })
  ).ok;
}

export async function requestAccommodation(attemptId: string, type: string): Promise<boolean> {
  return (
    await api<unknown>("POST", `/v1/attempts/${attemptId}/accommodations`, { attempt: attemptId, body: { type } })
  ).ok;
}
