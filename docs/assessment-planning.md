# Assessment planning

From **Assessments → Compare plans** open `/org/assessments/plan` as a recruiter. Use either the English or Persian interface.

1. Choose a role or an earlier workspace assessment as a reference. Alternatively, paste a public job description or open a local TXT or Markdown file. Text stays in the browser until you request suggestions. Remove any personal or confidential material first. The suggestion endpoint asks Core for skill extraction and optional model guidance, and can fall back to catalogue keywords. A draft stores the selected tests and title only.
2. Set a limit between 5 and 180 minutes and a maximum of 1–10 tests. The suggestion covers as many distinct target skills as possible. It chooses one test per skill, preferring reference tests when two plans have equal coverage, then shorter plans. Compare missing skills, time and question count. This describes the plan and makes no recommendation about a person.
3. Copy the reference, apply the suggestion or choose library tests manually. The app shows up to 100 recent items per list. Custom and unavailable tests are flagged and block copying a whole reference. Earlier drafts retain their original versions. A new copy uses current library versions, fresh organization defaults and the order you specify. Check coding tools, accessibility and the fit of each test before publishing.
4. Supply a name and save. The planner creates a separate draft. Open the saved draft to review it, or change the selection and save another version. Publishing and inviting people remain separate actions.

## API behavior

The planner submits `POST /v1/assessments` with a unique idempotency key per save, ordered `test_ids`, matching `reviewed_versions` keyed by test ID, `max_minutes`, `title` and `publish: false`. The API rejects duplicate or unavailable tests, mismatched or stale versions, over-budget plans, incompatible template/skill inputs and automatic publication. Other creation paths retain their existing behavior when `reviewed_versions` is absent.

## Reproduce in OpenSandbox

Use disposable databases and the Core integration harness. Set `CORE_TEST_POSTGRES`, `CORE_TEST_REDIS`, `TAVAN_TEST_POSTGRES` and `TAVAN_TEST_REDIS` to isolated stores. Use database names containing `test` and a fresh Tavan database. Start Mailpit and install Core and Tavan dependencies in the sandbox. Run these commands from the Core repository.

```sh
export TAVAN_TEST_ROOT="$(cd ../tavan-temp && pwd)"
cp ../vaght-temp/tests/cross_product/booking.py tests/integration/shared_product.py
cp "$TAVAN_TEST_ROOT/tests/cross_product/plan.py" tests/integration/test_live_plan.py
.venv/bin/pytest -qs tests/integration/test_live_plan.py
```

The shared launcher starts a real Tavan API and migrates its database. The test signs in through Core, installs a workspace, seeds the test catalogue and creates and retrieves two independent drafts, including a repeat of each save with the same key.

### Reviewing a new version

Use the draft filter in the assessment list and search for the title. To change a published assessment, choose **Make a new version**. The draft compares each question or library test to the version in its source assessment. Review additions, version changes, removals and any questions still awaiting approval before publishing. Earlier invitations and attempts keep their original question versions.

Recruiters receive `publication_review` from `GET /v1/assessments/{id}` for a draft. It includes `rows` with component and source IDs, prior and proposed versions, readiness and a review key. The response omits prompts, rubrics and answer keys. After a human reviews the rows, send `publication_review.key` as the `X-Tavan-Review` header to `POST /v1/assessments/{id}/publish`. If Tavan returns 412, read the draft again and review the changes. A 422 can indicate a question still awaiting approval. The web builder always sends the header. Legacy API clients can still omit it and should adopt it to catch a changed draft.
