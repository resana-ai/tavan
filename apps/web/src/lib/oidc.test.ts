import { describe, expect, it } from "vitest";
import { pkceChallenge, randomToken, safeReturnTo, seal, unseal } from "./oidc";

describe("safeReturnTo", () => {
  it("keeps same-origin paths and refuses anything else", () => {
    expect(safeReturnTo("/org/assessments?status=active")).toBe("/org/assessments?status=active");
    for (const bad of [
      "https://evil.example",
      "//evil.example",
      "/\\evil",
      "javascript:alert(1)",
      "",
      null,
      undefined,
    ]) {
      expect(safeReturnTo(bad as string | null | undefined)).toBe("/dashboard");
    }
  });
});

describe("seal and unseal", () => {
  it("round-trips a value and rejects a tampered one", async () => {
    const sealed = await seal({ state: "s", verifier: "v", returnTo: "/me/badges" });
    expect(await unseal(sealed)).toEqual({ state: "s", verifier: "v", returnTo: "/me/badges" });
    const [payload, signature] = sealed.split(".");
    expect(await unseal(`${payload}x.${signature}`)).toBeNull();
    expect(await unseal(undefined)).toBeNull();
  });
});

describe("PKCE", () => {
  it("makes a base64url challenge and different random tokens", async () => {
    expect(await pkceChallenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk")).toBe(
      "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
    );
    expect(randomToken()).not.toBe(randomToken());
  });
});
