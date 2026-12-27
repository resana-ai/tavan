import { act, fireEvent, render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, expect, it } from "vitest";
import { currentLoginPage, SignInHere } from "./sign-in-here";

afterEach(() => window.history.replaceState(null, "", "/"));

it("does not reopen the previous sign-in error on a successful return", () => {
  window.history.replaceState(null, "", "/en?auth=failed#features");
  expect(currentLoginPage()).toBe("/en#features");
});

it("keeps the server link stable and sends the current tab and filters to this site", () => {
  const signIn = (
    <SignInHere returnTo="/en/qa" onClick={(event) => event.preventDefault()}>
      Sign in
    </SignInHere>
  );
  const target = "/en/qa?role=1&role=2&term=one%2Btwo#results";
  window.history.replaceState(null, "", target);
  expect(renderToString(signIn)).toContain("returnTo=%2Fen%2Fqa");
  expect(renderToString(signIn)).not.toContain("term");
  render(signIn);
  const link = screen.getByRole("link", { name: "Sign in" }) as HTMLAnchorElement;
  const url = () => new URL(link.href);
  expect(url().origin).toBe(window.location.origin);
  expect(url().pathname).toBe("/api/auth/login");
  expect(url().searchParams.get("returnTo")).toBe(target);
  const page = "/qa?role=2#details";
  act(() => {
    window.history.replaceState(null, "", page);
    window.dispatchEvent(new Event("popstate"));
  });
  expect(url().searchParams.get("returnTo")).toBe(page);
  window.history.replaceState(null, "", "/qa?role=3#details");
  fireEvent.click(link);
  expect(url().searchParams.get("returnTo")).toBe("/qa?role=3#details");
});
