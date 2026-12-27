import { describe, expect, it } from "vitest";
import { launchUrl, pick, practiceAnswer } from "./locale";

describe("pick", () => {
  it("takes the language of the page and falls back to the other", () => {
    expect(pick("fa", { title_fa: "آزمون", title_en: "Test" }, "title")).toBe("آزمون");
    expect(pick("en", { title_fa: "آزمون", title_en: "Test" }, "title")).toBe("Test");
    expect(pick("en", { title_fa: "فقط فارسی" }, "title")).toBe("فقط فارسی");
  });
});

describe("launchUrl", () => {
  it.each([
    ["en", "/launch", "/en/launch"],
    ["en", "/en/launch", "/en/launch"],
    ["fa", "/launch", "/launch"],
    [undefined, "/launch", "/launch"],
  ])("preserves the %s attempt language at %s", (locale, path, expected) => {
    const url = new URL(
      launchUrl(
        {
          attempt: { id: "att_1", locale },
          token: "attempt-token",
          player_url: "https://player.example.test" + path,
        },
        "device",
      ),
    );
    expect(url.pathname).toBe(expected);
    expect(url.search).toBe("");
    expect(new URLSearchParams(url.hash.slice(1)).get("t")).toBe("attempt-token");
  });
  it("puts the token and device in the fragment, never in the query", () => {
    const url = new URL(
      launchUrl({ attempt: { id: "att_1" }, token: "a.b.c", player_url: "http://localhost:3710/launch" }, "dev-1"),
    );
    expect(url.search).toBe("");
    expect(new URLSearchParams(url.hash.slice(1)).get("t")).toBe("a.b.c");
    expect(new URLSearchParams(url.hash.slice(1)).get("d")).toBe("dev-1");
    expect(new URLSearchParams(url.hash.slice(1)).get("a")).toBe("att_1");
  });
});

describe("practiceAnswer", () => {
  it("shows a saved numeric answer including zero and legacy numbers", () => {
    expect(practiceAnswer("en", { value: 0 }, [])).toBe("0");
    expect(practiceAnswer("fa", { value: "۲٫۵" }, [])).toBe("۲٫۵");
    expect(practiceAnswer("en", { number: 4 }, [])).toBe("4");
    expect(practiceAnswer("en", { value: " " }, [])).toBeNull();
    expect(practiceAnswer("en", { text: " " }, [])).toBeNull();
  });
  it("uses local punctuation and does not render an empty selection as an answer", () => {
    const options = [
      { id: "x", text_md: "One" },
      { id: "y", text_md: "Two" },
    ];
    const answer = { choice_ids: ["x", "y"] };
    expect(practiceAnswer("en", answer, options)).toBe("One, Two");
    expect(practiceAnswer("fa", answer, options)).toBe("One، Two");
    expect(practiceAnswer("fa", { choice_ids: [] }, options)).toBeNull();
    expect(practiceAnswer("en", undefined, options)).toBeNull();
  });
});
