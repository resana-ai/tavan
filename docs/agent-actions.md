# What the assistant can do in Tavan

Printed by `python -m tavan_api.mcp.actions`; do not edit it here. A test compares
it with the routes of the API: a new action without a tool or a reason fails.

- `read` looks. `write` changes only the person's own account or company and can be undone.
- `outward`: another person sees it, or it books or sends. It waits until the person agrees.
- `critical`: the tool does nothing. It answers with the page and what to fill in there.
- `(after a yes)`: a `critical` tool that acts, always after the person's yes to that one change.
- `(person)`: the route answers only a person. An agent gets the page, as for `critical`.
- `(own)`: only Resana's own assistant may do it; an outside app cannot.

| Action of the API | Tool | Class | Page |
|---|---|---|---|
| `GET /tests` | `search_tests` | read | `/tests` |
| `GET /tests/{slug}` | `get_test` | read | `/tests/{slug}` |
| `GET /tests/{slug}/sample` | `get_sample_questions` | read | `/tests/{slug}` |
| `GET /role-templates` | `list_role_templates` | read | `/org/assessments/new` |
| `GET /role-templates/{template_id}` | `get_role_template` | read | `/org/assessments/new` |
| `GET /languages` | `list_programming_languages` | read | `/tests` |
| `GET /assessments/{assessment_id}/results` | `list_assessment_results` | read | `/org/assessments/{assessment_id}/results` |
| `POST /assessments/{assessment_id}/results/exports` | `export_test_results` | critical | `/org/assessments/{assessment_id}/results` |
| `POST /assessments/{assessment_id}/comparisons` | `compare_test_results` | read | `/org/assessments/{assessment_id}/results` |
| `GET /attempts/by-ref` | `find_test_result` | read | `/org/assessments` |
| `GET /attempts/{attempt_id}/report` | `get_candidate_test_report` | read | `/org/attempts/{attempt_id}` |
| `GET /attempts/{attempt_id}/report/code` | `get_candidate_code` | read | `/org/attempts/{attempt_id}` |
| `POST /practice-attempts` | `start_practice_test` | critical | `/practice/{test}` |
| `POST /badge-exams/{test_id}/attempts` | `start_badge_exam` | critical | `/tests` |
| `POST /assessments/{assessment_id}/preview-attempts` | none: starting a test stays with the person | | |
| `POST /attempts/resume` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `GET /attempts/{attempt_id}` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `GET /attempts/{attempt_id}/sections/{n}` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `PUT /attempts/{attempt_id}/responses/{item_id}` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `PUT /attempts/{attempt_id}/marks/{item_id}` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `DELETE /attempts/{attempt_id}/marks/{item_id}` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/sections/{n}/close` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/heartbeat` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/events` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/pause` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/resume` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/resume-codes` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/item-reports` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/submit` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `POST /attempts/{attempt_id}/accommodations` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `GET /attempts/{attempt_id}/result` | `get_attempt_result` | read | |
| `POST /attempts/{attempt_id}/runs` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `GET /attempts/{attempt_id}/runs/{run_id}` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `GET /attempts/{attempt_id}/feedback/{item_id}` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `GET /attempts/{attempt_id}/stream` | none: a candidate's answers are never written or sent by the assistant: the person takes the test | | |
| `GET /assessments` | `list_assessments` | read | |
| `POST /assessments` | `create_assessment` | write | |
| `POST /assessments/from-job` | `suggest_assessment_from_job` | read | `/org/assessments/new` |
| `GET /assessments/{assessment_id}` | `get_assessment` | read | `/org/assessments/{assessment_id}` |
| `PATCH /assessments/{assessment_id}` | `update_assessment` | write | `/org/assessments/{assessment_id}` |
| `DELETE /assessments/{assessment_id}` | `delete_assessment` | critical | `/org/assessments/{assessment_id}` |
| `POST /assessments/{assessment_id}/publish` | `publish_assessment` | outward | `/org/assessments/{assessment_id}` |
| `POST /assessments/{assessment_id}/archive` | `archive_assessment` | outward | `/org/assessments/{assessment_id}` |
| `POST /assessments/{assessment_id}/duplicate` | `duplicate_assessment` | write | `/org/assessments/{assessment_id}` |
| `POST /assessments/{assessment_id}/ai-drafts` | `draft_test_questions` | write (own) | `/org/assessments/{assessment_id}` |
| `GET /assessments/{assessment_id}/stats` | `get_assessment_statistics` | read | `/org/assessments/{assessment_id}` |
| `POST /assessments/{assessment_id}/invitations` | `invite_to_assessment` | outward | |
| `POST /assessments/{assessment_id}/invitation-imports` | none: a file from the person's device: it is chosen on the page | | |
| `GET /assessments/{assessment_id}/invitations` | `list_test_invitations` | read | `/org/assessments/{assessment_id}` |
| `GET /invitations/{invitation_id}` | `get_test_invitation` | read | `/org/assessments` |
| `POST /invitations/{invitation_id}/resend` | `resend_test_invitation` | outward | `/org/assessments` |
| `POST /invitations/{invitation_id}/extend` | `extend_test_deadline` | outward | `/org/assessments` |
| `POST /invitations/{invitation_id}/cancel` | `cancel_test_invitation` | outward | `/org/assessments` |
| `GET /assessments/{assessment_id}/extension-requests` | `list_extension_requests` | read | `/org/assessments/{assessment_id}` |
| `POST /extension-requests/{request_id}/decision` | `answer_extension_request` | outward | `/org/assessments` |
| `GET /assessments/{assessment_id}/public-links` | `list_public_test_links` | read | `/org/assessments/{assessment_id}` |
| `POST /assessments/{assessment_id}/public-links` | `create_public_test_link` | outward | `/org/assessments/{assessment_id}` |
| `DELETE /public-links/{link_id}` | `close_public_test_link` | outward | `/org/assessments` |
| `GET /invitations/{token}/landing` | none: the candidate's own page, opened by a private address | | |
| `POST /invitations/{token}/consent` | none: the candidate's own page, opened by a private address | | |
| `POST /invitations/{token}/extension-requests` | none: the candidate's own page, opened by a private address | | |
| `POST /invitations/{token}/withdraw` | none: the candidate's own page, opened by a private address | | |
| `POST /invitations/{token}/attempts` | none: starting a test stays with the person | | |
| `GET /public-links/{token}/captcha` | none: the candidate's own page, opened by a private address | | |
| `POST /public-links/{token}/otp` | none: the candidate's own page, opened by a private address | | |
| `POST /public-links/{token}/attempts` | none: starting a test stays with the person | | |
| `GET /items` | `list_questions` | read (own) | `/org/items` |
| `POST /items` | `create_question` | write (own) | `/org/items` |
| `GET /items/{item_id}` | `get_question` | read (own) | `/org/items` |
| `PATCH /items/{item_id}` | `update_draft_question` | write (own) | `/org/items` |
| `PATCH /items/{item_id}` | `update_question` | critical (after a yes) (own) | `/org/items` |
| `POST /items/{item_id}/submit-review` | `send_question_to_review` | critical (after a yes) (own) | `/org/items` |
| `POST /items/{item_id}/approve` | `approve_question` | critical | `/org/items` |
| `POST /items/{item_id}/reject` | `reject_question` | outward | `/org/items` |
| `POST /items/{item_id}/retire` | `retire_question` | critical (after a yes) (own) | `/org/items` |
| `POST /items/{item_id}/bias-lint` | `check_draft_question_for_bias` | write (own) | `/org/items` |
| `POST /items/{item_id}/bias-lint` | `check_question_for_bias` | critical (after a yes) (own) | `/org/items` |
| `GET /items/{item_id}/stats` | `get_question_statistics` | read (own) | `/org/items` |
| `POST /items/{item_id}/rescore` | `rescore_question` | critical (own) | `/org/items` |
| `POST /items/imports` | none: a file from the person's device: it is chosen on the page | | |
| `GET /items/imports/{import_id}` | none: a file from the person's device: it is chosen on the page | | |
| `GET /review-tasks` | `list_grading_tasks` | read (person) | `/org/review` |
| `GET /review-tasks/{task_id}` | `get_grading_task` | read (person) | `/org/review` |
| `POST /review-tasks/{task_id}/claim` | `take_grading_task` | write (person) | `/org/review` |
| `POST /review-tasks/{task_id}/release` | `return_grading_task` | write (person) | `/org/review` |
| `POST /attempts/{attempt_id}/grades` | `grade_answer` | critical | `/org/review` |
| `GET /integrity-reports/{attempt_id}` | `get_integrity_report` | read | `/org/attempts/{attempt_id}` |
| `POST /integrity-reports/{attempt_id}/candidate-statements` | `explain_integrity_flag` | outward | `/me/attempts/{attempt_id}` |
| `POST /integrity-reports/{attempt_id}/decisions` | `decide_integrity_flag` | critical | `/org/attempts/{attempt_id}` |
| `POST /attempts/{attempt_id}/appeals` | `appeal_my_result` | outward | `/me/attempts/{attempt_id}` |
| `POST /appeals/{appeal_id}/decisions` | `decide_appeal` | critical | `/org/review` |
| `POST /badges/verify` | `verify_badge` | read | `/b/{badge_id}` |
| `GET /badges/{badge_id}/page` | `verify_badge` | read | |
| `GET /badges/{badge_id}` | none: raw picture or machine format of a badge, taken from /me/badges | | |
| `GET /status-lists/{list_id}` | none: raw picture or machine format of a badge, taken from /me/badges | | |
| `GET /me/badges` | `list_my_badges` | read | |
| `PATCH /me/badges/{badge_id}` | `update_my_badge` | critical (after a yes) (own) | `/me/badges` |
| `DELETE /me/badges/{badge_id}` | `delete_my_badge` | critical (own) | `/me/badges` |
| `GET /me/badges/{badge_id}/image.png` | none: raw picture or machine format of a badge, taken from /me/badges | | |
| `GET /badges/{badge_id}/image.png` | none: raw picture or machine format of a badge, taken from /me/badges | | |
| `GET /me/badges/{badge_id}/qr.svg` | none: raw picture or machine format of a badge, taken from /me/badges | | |
| `GET /me/badges/{badge_id}/linkedin` | `get_badge_linkedin_link` | read | `/me/badges` |
| `POST /me/badges/{badge_id}/renewals` | `renew_badge` | critical (own) | `/me/badges` |
| `GET /me` | none: the page's own start-up call; core.whoami says who the person is | | |
| `GET /me/attempts` | `list_my_attempts` | read | `/me/attempts` |
| `GET /me/progress` | `get_my_progress` | read | `/me/progress` |
| `GET /me/entitlements` | `get_my_exam_credits` | read | `/me/settings` |
| `POST /badge-exams/{test_id}/checkout` | `buy_badge_exam` | critical | `/tests` |
| `GET /me/settings` | `get_my_settings` | read | `/me/settings` |
| `PATCH /me/settings` | `update_my_settings` | write | `/me/settings` |
| `GET /me/export` | `export_my_data` | critical | `/me/settings` |
| `POST /dev/credits` | none: test help, off in production | | |
| `GET /org/settings` | `get_company_settings` | read (own) | `/org/assessments` |
| `PATCH /org/settings` | `update_company_settings` | critical (after a yes) (own) | `/org/assessments` |
| `GET /org/usage` | `get_test_usage` | read (person) | `/org/settings/billing` |
| `POST /webhooks` | none: developer settings | | |
| `GET /webhooks` | none: developer settings | | |
| `DELETE /webhooks/{webhook_id}` | none: developer settings | | |
| `POST /webhooks/{webhook_id}/test` | none: developer settings | | |
| `GET /webhooks/{webhook_id}/deliveries` | none: developer settings | | |
| `GET /org/member-roles` | `list_member_roles` | read (person) | `/org/settings/members` |
| `POST /org/member-roles` | `give_member_role` | critical (own) | `/org/settings/members` |
| `DELETE /org/member-roles/{user_id}/{role}` | `remove_member_role` | critical (own) | `/org/settings/members` |
| `GET /ops/tests` | none: Resana staff only: a person does it | | |
| `POST /ops/tests` | none: Resana staff only: a person does it | | |
| `PATCH /ops/tests/{test_id}` | none: Resana staff only: a person does it | | |
| `POST /ops/tests/{test_id}/cut-scores` | none: Resana staff only: a person does it | | |
| `GET /ops/tests/{test_id}/review` | none: Resana staff only: a person does it | | |
| `POST /ops/tests/{test_id}/review` | none: Resana staff only: a person does it | | |
| `POST /ops/items` | none: Resana staff only: a person does it | | |
| `GET /ops/calibration` | none: Resana staff only: a person does it | | |
| `POST /ops/calibration/{item_id}/apply` | none: Resana staff only: a person does it | | |
| `GET /ops/item-reports` | none: Resana staff only: a person does it | | |
| `POST /ops/item-reports/{report_id}/resolve` | none: Resana staff only: a person does it | | |
| `GET /ops/accommodations` | none: Resana staff only: a person does it | | |
| `POST /ops/accommodations/{accommodation_id}/decision` | none: Resana staff only: a person does it | | |
| `POST /ops/attempts/{attempt_id}/void` | none: Resana staff only: a person does it | | |
| `GET /ops/leak-alerts` | none: Resana staff only: a person does it | | |
| `POST /badges/{badge_id}/revoke` | none: Resana staff only: a person does it | | |
| `POST /integrations/sohbat/runs` | none: address of another product | | |
| `GET /integrations/sohbat/runs/{run_id}` | none: address of another product | | |
