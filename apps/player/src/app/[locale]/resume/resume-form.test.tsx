import { UIProvider } from "@resana/ui/provider";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { resumeWithCode } from "@/lib/start-actions";
import { ResumeForm } from "./resume-form";

const open = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push: open }) }));
vi.mock("@/lib/start-actions", () => ({ resumeWithCode: vi.fn() }));

const labels = { en: { ...en.resume, name: en.meta.name }, fa: { ...fa.resume, name: fa.meta.name } };

afterEach(() => {
  vi.clearAllMocks();
  window.history.replaceState(null, "", "/");
  document.documentElement.removeAttribute("lang");
  document.documentElement.removeAttribute("dir");
});

describe("resume language", () => {
  it.each(["en", "fa"] as const)("makes the %s controls available together after hydration", async (initial) => {
    const next = initial === "fa" ? "en" : "fa";
    const view = (
      <UIProvider locale={initial}>
        <ResumeForm initial={initial} labels={labels} />
      </UIProvider>
    );
    const host = document.createElement("div");
    host.innerHTML = renderToString(view);
    expect(host.querySelectorAll("input:disabled")).toHaveLength(2);
    expect(host.querySelectorAll("button:disabled")).toHaveLength(2);
    expect(host.querySelector("noscript")?.innerHTML).toContain(labels[initial].noScript);
    document.body.appendChild(host);
    render(view, { container: host, hydrate: true });
    expect(host.querySelectorAll("input:enabled")).toHaveLength(2);
    expect(host.querySelectorAll("button:enabled")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: next === "fa" ? "Persian" : "English" }));
    expect(screen.getByRole("heading")).toHaveTextContent(labels[next].title);
    expect(resumeWithCode).not.toHaveBeenCalled();
  });

  it.each(["en", "fa"] as const)("keeps private fields in memory when leaving %s", async (initial) => {
    const user = userEvent.setup();
    const next = initial === "en" ? "fa" : "en";
    const target = (next === "fa" ? "" : "/en") + "/resume?view=qa#main";
    window.history.replaceState(null, "", (initial === "en" ? "/en" : "") + "/resume?view=qa#main");
    render(
      <UIProvider locale={initial}>
        <ResumeForm initial={initial} labels={labels} />
      </UIProvider>,
    );
    const [attempt, code] = screen.getAllByRole("textbox");
    await user.type(attempt!, "att_test");
    await user.type(code!, "123456");
    const toggle = screen.getByRole("button", { name: initial === "fa" ? "English" : "Persian" });
    expect(toggle).toHaveAttribute("lang", "en");
    toggle.focus();
    await user.keyboard("{Enter}");
    expect(toggle).toHaveFocus();
    expect(screen.getByRole("heading")).toHaveTextContent(labels[next].title);
    expect(attempt).toHaveValue("att_test");
    expect(code).toHaveValue("123456");
    expect(window.location.href).toBe(window.location.origin + target);
    expect(JSON.stringify(window.history.state)).not.toMatch(/att_test|123456/);
    expect(resumeWithCode).not.toHaveBeenCalled();
    vi.mocked(resumeWithCode).mockResolvedValueOnce({ ok: true, attemptId: "att_test" });
    await user.click(screen.getByRole("button", { name: labels[next].go }));
    await waitFor(() => expect(open).toHaveBeenCalledWith("/a/att_test/s/0/q/0", { locale: next }));
    expect(resumeWithCode).toHaveBeenCalledTimes(1);
  });
});
