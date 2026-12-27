import { expect, it, vi } from "vitest";
import { allChoices } from "./choice-pages";

it("keeps older choices and removes duplicates between pages", async () => {
  const read = vi
    .fn()
    .mockResolvedValueOnce({ items: [{ id: "recent", title: "New" }], next_cursor: "2" })
    .mockResolvedValueOnce({
      items: [
        { id: "recent", title: "New" },
        { id: "old", title: "Past" },
      ],
    });
  await expect(allChoices(read)).resolves.toEqual([
    { id: "recent", title: "New" },
    { id: "old", title: "Past" },
  ]);
  expect(read).toHaveBeenLastCalledWith("2");
});

it("fails on a repeated cursor instead of fetching forever", async () => {
  const read = vi.fn().mockResolvedValue({ items: [], next_cursor: "loop" });
  await expect(allChoices(read)).rejects.toThrow("repeated page cursor");
  expect(read).toHaveBeenCalledTimes(2);
});

it("does not keep a partial selector after a permission change", async () => {
  const read = vi
    .fn()
    .mockResolvedValueOnce({ items: [{ id: "recent", title: "New" }], next_cursor: "2" })
    .mockResolvedValueOnce(null);
  await expect(allChoices(read)).resolves.toEqual([]);
});
