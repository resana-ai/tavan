import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SyncEngine } from "./engine";
import { openStore } from "./store";
import type { Net, NetRequest, Store } from "./types";

let store: Store;
let counter = 0;

beforeEach(async () => {
  store = await openStore(`test-${counter++}`);
});

/** A fake server: versions per item, a switch for the network, and a log of what arrived. */
function server() {
  const versions = new Map<string, number>();
  const log: NetRequest[] = [];
  const state = {
    online: true,
    status: 200,
    code: undefined as string | undefined,
    attemptStatus: undefined as string | undefined,
  };
  const net: Net = async (request) => {
    if (!state.online) throw new TypeError("network down");
    log.push(request);
    if (request.method === "PUT" && request.path.includes("/responses/")) {
      if (state.status !== 200)
        return { status: state.status, json: { code: state.code, attempt_status: state.attemptStatus, title: "x" } };
      const item = request.path.split("/").pop() as string;
      const expected = request.headers?.["If-Match"];
      const current = versions.get(item) ?? 0;
      if (expected !== `"${current}"`) return { status: 412, json: { code: "response_version_conflict" } };
      versions.set(item, current + 1);
      return { status: 200, json: { item_id: item, version: current + 1 } };
    }
    if (request.method === "GET")
      return { status: 200, json: { saved: Object.fromEntries([...versions].map(([k, v]) => [k, { version: v }])) } };
    return { status: 204, json: null };
  };
  return { net, log, state, versions };
}

const engine = (net: Net) =>
  new SyncEngine("att_1", store, net, {
    debounceMs: 0,
    schedule: ((fn: () => void) => {
      void fn;
      return 0;
    }) as never,
  });

describe("SyncEngine", () => {
  it("keeps an answer typed offline and sends it, once, when the network is back", async () => {
    const s = server();
    s.state.online = false;
    const e = engine(s.net);
    await e.save("itm_a", 0, { answer: { choice_ids: ["b"] } });
    await e.flush();
    expect((await e.state()).status).toBe("offline");
    expect((await store.getAnswer("att_1:itm_a"))?.dirty).toBe(true);
    s.state.online = true;
    await e.reconnect();
    expect((await e.state()).status).toBe("saved");
    expect(s.log.filter((r) => r.method === "PUT")).toHaveLength(1);
    expect(s.versions.get("itm_a")).toBe(1);
  });

  it("loses nothing across a five minute outage with many edits", async () => {
    const s = server();
    const e = engine(s.net);
    s.state.online = false;
    for (let i = 0; i < 20; i++) await e.save(`itm_${i % 5}`, 0, { answer: { text: `v${i}` } });
    await e.flush();
    s.state.online = true;
    await e.reconnect();
    for (let i = 0; i < 5; i++)
      expect(await store.getAnswer(`att_1:itm_${i}`)).toMatchObject({
        dirty: false,
        body: { answer: { text: `v${15 + i}` } },
      });
    expect((await e.state()).pending).toBe(0);
  });

  it("leaves the answer dirty when the person kept typing during a save", async () => {
    const s = server();
    const e = engine(async (request) => {
      if (request.method === "PUT") await e.save("itm_a", 0, { answer: { text: "newer" } });
      return s.net(request);
    });
    await e.save("itm_a", 0, { answer: { text: "older" } });
    await e.flush();
    expect(await store.getAnswer("att_1:itm_a")).toMatchObject({ dirty: true, body: { answer: { text: "newer" } } });
  });

  it("recovers from a version conflict by reading the server's version", async () => {
    const s = server();
    s.versions.set("itm_a", 4);
    const e = engine(s.net);
    await e.save("itm_a", 0, { answer: { text: "x" } });
    await e.flush();
    expect(s.versions.get("itm_a")).toBe(5);
    expect((await e.state()).status).toBe("saved");
  });

  it("stops and reports when the deadline has passed", async () => {
    const s = server();
    s.state.status = 409;
    s.state.code = "attempt_deadline_passed";
    const e = engine(s.net);
    await e.save("itm_a", 0, { answer: { text: "late" } });
    await e.flush();
    expect((await e.state()).status).toBe("closed");
  });

  it("stops when the attempt is already handed in, and waits while it is paused", async () => {
    const s = server();
    s.state.status = 409;
    s.state.code = "attempt_not_active";
    s.state.attemptStatus = "paused";
    const e = engine(s.net);
    await e.save("itm_a", 0, { answer: { text: "x" } });
    await e.flush();
    expect((await e.state()).status).not.toBe("closed");
    s.state.attemptStatus = "submitted";
    await e.flush();
    expect((await e.state()).status).toBe("closed");
  });

  it("sends marks and signals after the answers, in order", async () => {
    const s = server();
    const e = engine(s.net);
    await e.op("mark", "PUT", "/v1/attempts/att_1/marks/itm_a");
    await e.save("itm_a", 0, { answer: { text: "x" } });
    await e.op("signal", "POST", "/v1/attempts/att_1/events", { events: [] });
    await e.flush();
    expect(
      s.log.map(
        (r) =>
          `${r.method} ${r.path.split("/").at(-1) === "events" ? "events" : r.path.split("/").slice(-2).join("/")}`,
      ),
    ).toEqual(["PUT responses/itm_a", "PUT marks/itm_a", "POST events"]);
  });

  it("keeps working after a flaky server answer", async () => {
    const s = server();
    s.state.status = 503;
    const e = engine(s.net);
    await e.save("itm_a", 0, { answer: { text: "x" } });
    await e.flush();
    expect((await store.getAnswer("att_1:itm_a"))?.dirty).toBe(true);
    s.state.status = 200;
    await e.reconnect();
    expect((await store.getAnswer("att_1:itm_a"))?.dirty).toBe(false);
  });
});

describe("subscribe", () => {
  it("tells the screen about each change", async () => {
    const e = engine(server().net);
    const seen = vi.fn();
    e.subscribe(seen);
    await e.save("itm_a", 0, { answer: 1 });
    expect(seen).toHaveBeenCalled();
  });
});

it("serializes rapid local changes before checking whether submission is safe", async () => {
  const s = server();
  const e = engine(s.net);
  const writes = Array.from({ length: 18 }, (_, i) => e.save("itm_a", 0, { answer: { text: "value" + i } }));
  const ready = e.prepareSubmit();
  await Promise.all(writes);
  expect(await ready).toBe(true);
  const final = await store.getAnswer("att_1:itm_a");
  expect(final?.seq).toBe(18);
  expect(final?.dirty).toBe(false);
  expect(s.log[0]?.body).toMatchObject({ answer: { text: "value17" } });
});

it("blocks finalization after network or validation failure and reopens the persisted queue", async () => {
  const s = server();
  const e = engine(s.net);
  s.state.online = false;
  await e.save("itm_a", 0, { answer: { text: "persist this" } });
  expect(await e.prepareSubmit()).toBe(false);
  const fresh = engine(s.net);
  s.state.online = true;
  s.state.status = 422;
  expect(await fresh.prepareSubmit()).toBe(false);
  expect((await fresh.state()).status).toBe("rejected");
  s.state.status = 200;
  await fresh.save("itm_a", 0, { answer: { text: "corrected" } });
  expect(await fresh.prepareSubmit()).toBe(true);
  expect(s.versions.get("itm_a")).toBe(1);
});
