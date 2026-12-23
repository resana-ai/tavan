"use client";

import { type ComponentPropsWithRef, useSyncExternalStore } from "react";

function subscribe(changed: () => void) {
  window.addEventListener("hashchange", changed);
  window.addEventListener("popstate", changed);
  return () => {
    window.removeEventListener("hashchange", changed);
    window.removeEventListener("popstate", changed);
  };
}

function loginUrl(path: string) {
  return "/api/auth/login?returnTo=" + encodeURIComponent(path);
}

/** Do not show an old sign-in error after a successful retry from the header. */
export function currentLoginPage() {
  const { pathname, search, hash } = window.location;
  if (/^\/(?:en\/?|fa\/?)?$/.test(pathname) && search === "?auth=failed") return pathname + hash;
  return pathname + search + hash;
}

/** The destination goes to this site's login handler, never to the issuer. */
export function currentLoginUrl() {
  return loginUrl(currentLoginPage());
}

type Props = Omit<ComponentPropsWithRef<"a">, "href"> & { returnTo: string };

/** Keep cached pages deterministic on the server and recover the browser's filters and anchor. */
export function SignInHere({ returnTo, ...props }: Props) {
  const href = useSyncExternalStore(subscribe, currentLoginUrl, () => loginUrl(returnTo));
  return (
    <a
      {...props}
      href={href}
      referrerPolicy="no-referrer"
      onClickCapture={(event) => {
        // A client-only filter may have just called history.replaceState.
        event.currentTarget.href = currentLoginUrl();
        props.onClickCapture?.(event);
      }}
    />
  );
}
