import { fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AppealForm, StatementForm } from "@/app/[locale]/(app)/me/attempts/[id]/attempt-forms";
import { renderUI } from "@/test/intl";
import { AppealDecisionForm, EssayGradeForm, IntegrityDecisionForm } from "./review-forms";

vi.mock("@/lib/review-actions", () => ({ gradeEssay: vi.fn(), decideAppeal: vi.fn(), decideIntegrity: vi.fn() }));
vi.mock("@/app/[locale]/(app)/me/attempts/[id]/actions", () => ({ sendStatement: vi.fn(), fileAppeal: vi.fn() }));

afterEach(() => {
  vi.unstubAllGlobals();
});

it.each([
  { form: <StatementForm attemptId="a" />, name: "text", min: 3, max: 3000 },
  { form: <AppealForm attemptId="a" />, name: "statement", min: 5, max: 3000 },
  { form: <IntegrityDecisionForm attemptId="a" />, name: "reason", min: 5, max: 1000 },
  { form: <AppealDecisionForm appealId="b" />, name: "reason", min: 5, max: 1000 },
])("protects $name from accepting more than $max characters", async ({ form, name, min, max }) => {
  const proposal = "x".repeat(max + 1);
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ status: "ok", proposal })),
  );
  const { container } = renderUI(form, "en");
  const input = container.querySelector<HTMLTextAreaElement>(`textarea[name="${name}"]`)!;
  expect(input.minLength).toBe(min);
  expect(input.maxLength).toBe(max);
  const original = "Original explanation";
  fireEvent.change(input, { target: { value: original } });
  fireEvent.click(screen.getByRole("button", { name: "Refine with AI" }));
  fireEvent.click(screen.getByRole("button", { name: "Clearer" }));
  fireEvent.click(await screen.findByRole("button", { name: "Use this text" }));
  expect(input.value).toBe(original);
  expect(screen.getByText(/longer than this field allows/)).toBeVisible();
});

it("keeps an essay correction reason optional but bounded", () => {
  const { container } = renderUI(<EssayGradeForm attemptId="a" itemId="b" criteria={[]} hasAi={false} />);
  const reason = container.querySelector<HTMLTextAreaElement>('textarea[name="reason"]')!;
  expect(reason.maxLength).toBe(1000);
  expect(reason.required).toBe(false);
});
