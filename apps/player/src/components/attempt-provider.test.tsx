import "fake-indexeddb/auto";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { Component, type ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import ErrorPage from "@/app/[locale]/error";
import en from "@/i18n/messages/en.json";
import type { AttemptView } from "@/lib/types";
import { AttemptProvider, useAttempt } from "./attempt-provider";

vi.mock("@/i18n/navigation", () => {
  const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };
  return { useRouter: () => router, Link: ({ children }: { children: ReactNode }) => <span>{children}</span> };
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it.each(["scored", "submitted", "scored_provisional"])(
  "does not restart the timer or submit a %s receipt on reload",
  async (status) => {
    const send = vi.fn(async () => Response.json({ status, time_remaining_s: 0, disconnect_credit_s: 0 }));
    vi.stubGlobal("fetch", send);
    const initial = { id: "att_receipt", title: "Receipt", status, time_remaining_s: 0 } as AttemptView;
    render(
      <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
        <AttemptProvider initial={initial}>
          <Question />
        </AttemptProvider>
      </NextIntlClientProvider>,
    );
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 60));
      window.dispatchEvent(new Event("online"));
    });
    expect(send).not.toHaveBeenCalled();
  },
);

let broken = false;
let answer = "";
function Question() {
  const attempt = useAttempt();
  if (broken) throw new Error("drawing failed");
  return (
    <>
      <output>{attempt.sync.pending}</output>
      <button onClick={() => void attempt.save("itm_1", 0, { text: "forty two" } as never)}>type</button>
      <button
        onClick={() =>
          void attempt.localAnswers(0).then((all) => {
            answer = JSON.stringify(all.get("itm_1")?.body);
          })
        }
      >
        read
      </button>
    </>
  );
}

/** What Next does around the page: "Try again" asks the server and draws the page anew. */
class Boundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  override state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  override render() {
    return this.state.error ? (
      <ErrorPage
        error={this.state.error}
        retry={() => {
          broken = false;
          this.setState({ error: null });
        }}
      />
    ) : (
      this.props.children
    );
  }
}

it("keeps the answers of a running attempt over the error page and sends them once the server answers", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  let down = true;
  const sent: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (down) throw new TypeError("offline");
      if (init?.method === "PUT") sent.push(String(init.body));
      if (url.endsWith("/heartbeat"))
        return Response.json({ status: "in_progress", time_remaining_s: 500, disconnect_credit_s: 0 });
      return Response.json({ version: 1 });
    }),
  );
  const initial = {
    id: "att_1",
    title: "Excel",
    status: "in_progress",
    time_remaining_s: 600,
  } as unknown as AttemptView;
  const page = () => (
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <Boundary>
        <AttemptProvider initial={initial}>
          <Question />
        </AttemptProvider>
      </Boundary>
    </NextIntlClientProvider>
  );
  const view = render(page());
  await act(async () => {
    await new Promise((done) => setTimeout(done, 50));
  }); // the local store opens
  await userEvent.click(screen.getByText("type"));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("1"));

  broken = true;
  view.rerender(page());
  await userEvent.click(await screen.findByRole("button", { name: en.errors.retry }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("1"));
  await userEvent.click(screen.getByText("read"));
  await waitFor(() => expect(answer).toContain("forty two"));

  down = false;
  await act(async () => {
    window.dispatchEvent(new Event("online"));
  });
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("0"));
  expect(sent).toHaveLength(1);
  expect(sent[0]).toContain("forty two");
});

function FinalizeProbe() {
  const ctx = useAttempt();
  return (
    <>
      <span>{ctx.locked ? "locked" : ctx.sync.status}</span>
      <button disabled={!ctx.store} onClick={() => void ctx.save("q", 0, { answer: { text: "example" } })}>
        answer
      </button>
      <button onClick={() => void ctx.submit()}>submit</button>
    </>
  );
}

it("never finalizes while a save is failing and treats device lock as a conflict", async () => {
  let status = 503;
  const posts: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/heartbeat"))
        return Response.json({ status: "in_progress", time_remaining_s: 300, disconnect_credit_s: 0 });
      if (init?.method === "PUT") return Response.json({ version: 1 }, { status });
      if (url.endsWith("/submit")) posts.push(url);
      return Response.json({ code: "device_session_locked" }, { status: 409 });
    }),
  );
  const initial = { id: "att_gate", title: "Assessment", status: "in_progress", time_remaining_s: 300 } as AttemptView;
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <AttemptProvider initial={initial}>
        <FinalizeProbe />
      </AttemptProvider>
    </NextIntlClientProvider>,
  );
  await waitFor(() => expect(screen.getByText("answer")).toBeEnabled());
  await userEvent.click(screen.getByText("answer"));
  await screen.findByText("queued");
  await userEvent.click(screen.getByText("submit"));
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringContaining("/responses/q"), expect.anything()));
  expect(posts).toHaveLength(0);
  status = 200;
  await userEvent.click(screen.getByText("submit"));
  await screen.findByText("locked");
  expect(posts).toHaveLength(1);
});

it("shows outage allowance remaining after the server has already credited a previous outage", async () => {
  const state = { status: "in_progress", time_remaining_s: 715, disconnect_credit_s: 130 };
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(state)),
  );
  function TimeProbe() {
    const context = useAttempt();
    return (
      <output>
        {context.remaining} / {context.credit}
      </output>
    );
  }
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <AttemptProvider initial={{ id: "att_time", ...state, time_remaining_s: 720 } as AttemptView}>
        <TimeProbe />
      </AttemptProvider>
    </NextIntlClientProvider>,
  );
  expect(await screen.findByText("715 / 470")).toBeInTheDocument();
});
