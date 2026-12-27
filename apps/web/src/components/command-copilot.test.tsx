import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { hiringCopilot } from "@/lib/copilot";
import { CommandPalette } from "./command-palette";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
});

it("searches locally and opens only the matching workflow with a known workspace", async () => {
  const open = vi.spyOn(window, "open").mockReturnValue(null);
  const user = userEvent.setup();
  render(<CommandPalette url="https://core.example/copilot" product="tavan" org="org_hiring" locale="en" />);
  await user.keyboard("{Control>}k{/Control}");
  const field = await screen.findByRole("combobox");
  await user.type(field, "person@example.invalid{Enter}");
  expect(open).not.toHaveBeenCalled();
  await user.clear(field);
  await user.type(field, "interview{Enter}");
  expect(open).toHaveBeenCalledWith(
    "https://core.example/copilot?org=org_hiring&lang=en&playbook=interview_kit",
    "_blank",
    "noopener,noreferrer",
  );
});

it("matches the role required by Tavan's assessment list", () => {
  vi.stubEnv("RESANA_COPILOT_URL", "https://core.example/copilot");
  const org = { id: "org_hiring", name: "Example", role: "member" };
  const member = { org_id: org.id, orgs: [org], roles: ["member"], can: {} };
  expect(hiringCopilot(member)).toBeNull();
  expect(hiringCopilot({ ...member, roles: ["hiring_manager"] })?.org).toBe(org.id);
  expect(hiringCopilot({ ...member, can: { recruiter: true } })?.org).toBe(org.id);
  expect(hiringCopilot({ ...member, roles: ["hiring_manager"], org_id: "org_other" })).toBeNull();
});
