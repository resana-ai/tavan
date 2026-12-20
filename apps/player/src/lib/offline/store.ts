import { type DBSchema, type IDBPDatabase, openDB } from "idb";
import type { LocalAnswer, Op, Store } from "./types";

interface Schema extends DBSchema {
  answers: { key: string; value: LocalAnswer; indexes: { attempt: string } };
  ops: { key: number; value: Op; indexes: { attempt: string } };
  bundles: { key: string; value: unknown };
  meta: { key: string; value: unknown };
}

/** The IndexedDB behind the answer queue: answers, queued marks and signals, section bundles and small facts. */
export async function openStore(name = "tavan-player"): Promise<Store> {
  const db: IDBPDatabase<Schema> = await openDB<Schema>(name, 1, {
    upgrade(database) {
      database.createObjectStore("answers", { keyPath: "key" }).createIndex("attempt", "attemptId");
      database.createObjectStore("ops", { keyPath: "id", autoIncrement: true }).createIndex("attempt", "attemptId");
      database.createObjectStore("bundles");
      database.createObjectStore("meta");
    },
  });
  return {
    getAnswer: (key) => db.get("answers", key),
    putAnswer: async (answer) => void (await db.put("answers", answer)),
    answers: (attemptId) => db.getAllFromIndex("answers", "attempt", attemptId),
    addOp: async (op) => void (await db.add("ops", op as Op)),
    ops: async (attemptId) =>
      (await db.getAllFromIndex("ops", "attempt", attemptId)).sort((a, b) => (a.id ?? 0) - (b.id ?? 0)),
    deleteOp: (id) => db.delete("ops", id),
    putBundle: async (attemptId, section, bundle) => void (await db.put("bundles", bundle, `${attemptId}:${section}`)),
    getBundle: async <T>(attemptId: string, section: number) =>
      (await db.get("bundles", `${attemptId}:${section}`)) as T | undefined,
    putMeta: async (attemptId, name, value) => void (await db.put("meta", value, `${attemptId}:${name}`)),
    getMeta: async <T>(attemptId: string, name: string) =>
      (await db.get("meta", `${attemptId}:${name}`)) as T | undefined,
    async clear(attemptId) {
      const tx = db.transaction(["answers", "ops", "bundles", "meta"], "readwrite");
      for (const key of await tx.objectStore("answers").index("attempt").getAllKeys(attemptId))
        await tx.objectStore("answers").delete(key);
      for (const key of await tx.objectStore("ops").index("attempt").getAllKeys(attemptId))
        await tx.objectStore("ops").delete(key);
      for (const key of await tx.objectStore("bundles").getAllKeys())
        if (String(key).startsWith(`${attemptId}:`)) await tx.objectStore("bundles").delete(key);
      for (const key of await tx.objectStore("meta").getAllKeys())
        if (String(key).startsWith(`${attemptId}:`)) await tx.objectStore("meta").delete(key);
      await tx.done;
    },
  };
}
