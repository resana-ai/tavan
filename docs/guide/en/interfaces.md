# Tavan · Interfaces

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md) · [فارسی](../fa/interfaces.md)

With Core, compare available assessments and Sohbat interview rounds. Coordinate times in Vaght and record the human review separately from a candidate attempt.

<p align="center"><img src="../figures/connections.svg" alt="Service handoff and event delivery" width="496"></p>

Use the service base URL and audience-bound token for the target environment. Substitute identifiers from an authorized record. Inspect parameters, request fields and response types in the interactive reference before sending a request.

[Interactive reference](../../../apps/web/public/reference/index.html) · [Connections](../../explore.html?lang=en#connections) · [Filter tools](../../explore.html?lang=en#tools)

## Declared scopes

A dash means the public entry does not assert that flag. Verify effective permissions for the current session.

| Scope | Purpose | Assistant | Staff only |
| --- | --- | --- | --- |
| `tavan.attempts:write` | Manage your own test attempts | — | — |
| `tavan.badges:read` | See your badges | Yes | — |
| `tavan.badges:write` | Manage your badges | Yes | — |
| `tavan.assessments:read` | See the organisation's assessments | Yes | — |
| `tavan.assessments:write` | Manage the organisation's assessments | Yes | — |
| `tavan.invitations:write` | Manage assessment invitations | Yes | — |
| `tavan.results:read` | See candidate results and reports | Yes | — |
| `tavan.items:write` | Manage the organisation's question bank | Yes | — |
| `tavan.reviews:write` | Manage essay grades, integrity decisions and appeals | — | — |
| `tavan.sandbox:write` | Manage running code snippets in the sandbox | Yes | — |
| `tavan.org:admin` | Administer Tavan settings, API keys and webhooks | Yes | — |
| `tavan.ops` | Tavan staff operations: library, calibration, accommodations | — | Yes |

## MCP tools

<p align="center"><img src="../figures/tools.svg" alt="Workflow, tools and verification" width="496"></p>

Each row names a tool and its declared class. Read the tool policy and approval steps before a change.

| Tool | Class | Activation indicated in the reference |
| --- | --- | --- |
| `tavan.approve_question` | `critical` | No |
| `tavan.buy_badge_exam` | `critical` | No |
| `tavan.check_question_for_bias` | `critical` | No |
| `tavan.decide_appeal` | `critical` | No |
| `tavan.decide_integrity_flag` | `critical` | No |
| `tavan.delete_assessment` | `critical` | No |
| `tavan.delete_my_badge` | `critical` | No |
| `tavan.export_my_data` | `critical` | No |
| `tavan.export_test_results` | `critical` | No |
| `tavan.give_member_role` | `critical` | No |
| `tavan.grade_answer` | `critical` | No |
| `tavan.remove_member_role` | `critical` | No |
| `tavan.renew_badge` | `critical` | No |
| `tavan.rescore_question` | `critical` | No |
| `tavan.retire_question` | `critical` | No |
| `tavan.send_question_to_review` | `critical` | No |
| `tavan.start_badge_exam` | `critical` | No |
| `tavan.start_practice_test` | `critical` | No |
| `tavan.update_company_settings` | `critical` | No |
| `tavan.update_my_badge` | `critical` | No |
| `tavan.update_question` | `critical` | No |
| `tavan.answer_extension_request` | `outward` | No |
| `tavan.appeal_my_result` | `outward` | No |
| `tavan.archive_assessment` | `outward` | No |
| `tavan.cancel_test_invitation` | `outward` | No |
| `tavan.close_public_test_link` | `outward` | No |
| `tavan.create_public_test_link` | `outward` | No |
| `tavan.explain_integrity_flag` | `outward` | No |
| `tavan.extend_test_deadline` | `outward` | No |
| `tavan.invite_to_assessment` | `outward` | No |
| `tavan.publish_assessment` | `outward` | No |
| `tavan.reject_question` | `outward` | No |
| `tavan.resend_test_invitation` | `outward` | No |
| `tavan.compare_test_results` | `read` | No |
| `tavan.find_test_result` | `read` | No |
| `tavan.get_assessment` | `read` | No |
| `tavan.get_assessment_statistics` | `read` | No |
| `tavan.get_attempt_result` | `read` | No |
| `tavan.get_badge_linkedin_link` | `read` | No |
| `tavan.get_candidate_code` | `read` | No |
| `tavan.get_candidate_test_report` | `read` | No |
| `tavan.get_company_settings` | `read` | No |
| `tavan.get_grading_task` | `read` | No |
| `tavan.get_integrity_report` | `read` | No |
| `tavan.get_my_exam_credits` | `read` | No |
| `tavan.get_my_progress` | `read` | No |
| `tavan.get_my_settings` | `read` | No |
| `tavan.get_question` | `read` | No |
| `tavan.get_question_statistics` | `read` | No |
| `tavan.get_role_template` | `read` | No |
| `tavan.get_sample_questions` | `read` | No |
| `tavan.get_test` | `read` | No |
| `tavan.get_test_invitation` | `read` | No |
| `tavan.get_test_usage` | `read` | No |
| `tavan.list_assessment_results` | `read` | No |
| `tavan.list_assessments` | `read` | No |
| `tavan.list_extension_requests` | `read` | No |
| `tavan.list_grading_tasks` | `read` | No |
| `tavan.list_member_roles` | `read` | No |
| `tavan.list_my_attempts` | `read` | No |
| `tavan.list_my_badges` | `read` | No |
| `tavan.list_programming_languages` | `read` | No |
| `tavan.list_public_test_links` | `read` | No |
| `tavan.list_questions` | `read` | No |
| `tavan.list_role_templates` | `read` | No |
| `tavan.list_test_invitations` | `read` | No |
| `tavan.search_records` | `read` | No |
| `tavan.search_tests` | `read` | No |
| `tavan.suggest_assessment_from_job` | `read` | No |
| `tavan.verify_badge` | `read` | No |
| `tavan.check_draft_question_for_bias` | `write` | No |
| `tavan.create_assessment` | `write` | No |
| `tavan.create_question` | `write` | No |
| `tavan.draft_test_questions` | `write` | No |
| `tavan.duplicate_assessment` | `write` | No |
| `tavan.return_grading_task` | `write` | No |
| `tavan.run_code_snippet` | `write` | Yes |
| `tavan.take_grading_task` | `write` | No |
| `tavan.update_assessment` | `write` | No |
| `tavan.update_draft_question` | `write` | No |
| `tavan.update_my_settings` | `write` | No |

## Events

| Direction | Published contract names |
| --- | --- |
| Publishes | `tavan.invitation.status_changed`, `tavan.attempt.completed`, `tavan.attempt.scored`, `tavan.badge.issued`, `tavan.badge.revoked` |
| Consumes | `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked`, `core.entitlement.changed`, `core.org.closed`, `core.member.removed`, `core.product.installed`, `core.product.uninstalled`, `core.message.failed`, `core.message.delivered`, `core.approval.decided` |
| Webhooks | — |

Match the event identifier to the receiving record before replaying a delivery. Confirm the connection separately for this installation.

## HTTP operations

| Method | Path | Operation |
| --- | --- | --- |
| `GET` | `/.well-known/did.json` | Did Json |
| `POST` | `/v1/appeals/{appeal_id}/decisions` | Decide Appeal |
| `GET` | `/v1/assessments` | List Assessments |
| `POST` | `/v1/assessments` | Create Assessment |
| `POST` | `/v1/assessments/from-job` | Suggest From Job |
| `DELETE` | `/v1/assessments/{assessment_id}` | Delete Assessment |
| `GET` | `/v1/assessments/{assessment_id}` | Get Assessment |
| `PATCH` | `/v1/assessments/{assessment_id}` | Update Assessment |
| `POST` | `/v1/assessments/{assessment_id}/ai-drafts` | Draft Questions With Ai |
| `POST` | `/v1/assessments/{assessment_id}/archive` | Archive Assessment |
| `POST` | `/v1/assessments/{assessment_id}/comparisons` | Compare Attempts |
| `POST` | `/v1/assessments/{assessment_id}/duplicate` | Duplicate Assessment |
| `GET` | `/v1/assessments/{assessment_id}/extension-requests` | List Extension Requests |
| `POST` | `/v1/assessments/{assessment_id}/invitation-imports` | Invite From Csv |
| `GET` | `/v1/assessments/{assessment_id}/invitations` | List Invitations |
| `POST` | `/v1/assessments/{assessment_id}/invitations` | Invite Candidates |
| `POST` | `/v1/assessments/{assessment_id}/preview-attempts` | Start Preview Attempt |
| `GET` | `/v1/assessments/{assessment_id}/public-links` | List Public Links |
| `POST` | `/v1/assessments/{assessment_id}/public-links` | Create Public Link |
| `POST` | `/v1/assessments/{assessment_id}/publish` | Publish Assessment |
| `GET` | `/v1/assessments/{assessment_id}/results` | List Results |
| `POST` | `/v1/assessments/{assessment_id}/results/exports` | Export Results |
| `GET` | `/v1/assessments/{assessment_id}/stats` | Assessment Stats |
| `GET` | `/v1/attempts/by-ref` | Attempt By Ref |
| `POST` | `/v1/attempts/resume` | Resume Attempt |
| `GET` | `/v1/attempts/{attempt_id}` | Get Attempt |
| `POST` | `/v1/attempts/{attempt_id}/accommodations` | Request Accommodation |
| `POST` | `/v1/attempts/{attempt_id}/appeals` | Open Appeal |
| `POST` | `/v1/attempts/{attempt_id}/events` | Post Signals |
| `GET` | `/v1/attempts/{attempt_id}/feedback/{item_id}` | Practice Feedback |
| `POST` | `/v1/attempts/{attempt_id}/grades` | Submit Grade |
| `POST` | `/v1/attempts/{attempt_id}/heartbeat` | Post Heartbeat |
| `POST` | `/v1/attempts/{attempt_id}/item-reports` | Report Question |
| `DELETE` | `/v1/attempts/{attempt_id}/marks/{item_id}` | Unmark For Review |
| `PUT` | `/v1/attempts/{attempt_id}/marks/{item_id}` | Mark For Review |
| `POST` | `/v1/attempts/{attempt_id}/pause` | Pause Attempt |
| `GET` | `/v1/attempts/{attempt_id}/report` | Attempt Report |
| `GET` | `/v1/attempts/{attempt_id}/report/code` | Attempt Report Code |
| `PUT` | `/v1/attempts/{attempt_id}/responses/{item_id}` | Save Response |
| `GET` | `/v1/attempts/{attempt_id}/result` | Get Attempt Result |
| `POST` | `/v1/attempts/{attempt_id}/resume` | Resume Paused Attempt |
| `POST` | `/v1/attempts/{attempt_id}/resume-codes` | Create Resume Code |
| `POST` | `/v1/attempts/{attempt_id}/runs` | Run Code |
| `GET` | `/v1/attempts/{attempt_id}/runs/{run_id}` | Get Run |
| `GET` | `/v1/attempts/{attempt_id}/sections/{n}` | Get Section |
| `POST` | `/v1/attempts/{attempt_id}/sections/{n}/close` | Close Section |
| `GET` | `/v1/attempts/{attempt_id}/stream` | Attempt Stream |
| `POST` | `/v1/attempts/{attempt_id}/submit` | Submit Attempt |
| `POST` | `/v1/badge-exams/{test_id}/attempts` | Start Badge Exam Attempt |
| `POST` | `/v1/badge-exams/{test_id}/checkout` | Start Exam Checkout |
| `POST` | `/v1/badges/verify` | Verify Badge |
| `GET` | `/v1/badges/{badge_id}` | Get Badge Credential |
| `GET` | `/v1/badges/{badge_id}/image.png` | Public Badge Image |
| `GET` | `/v1/badges/{badge_id}/page` | Badge Page |
| `POST` | `/v1/badges/{badge_id}/revoke` | Revoke Badge |
| `POST` | `/v1/extension-requests/{request_id}/decision` | Decide Extension Request |
| `POST` | `/v1/integrations/sohbat/runs` | Sohbat Run Code |
| `GET` | `/v1/integrations/sohbat/runs/{run_id}` | Sohbat Get Run |
| `GET` | `/v1/integrity-reports/{attempt_id}` | Get Integrity Report |
| `POST` | `/v1/integrity-reports/{attempt_id}/candidate-statements` | Add Candidate Statement |
| `POST` | `/v1/integrity-reports/{attempt_id}/decisions` | Decide Integrity Flag |
| `GET` | `/v1/invitations/{invitation_id}` | Get Invitation |
| `POST` | `/v1/invitations/{invitation_id}/cancel` | Cancel Invitation |
| `POST` | `/v1/invitations/{invitation_id}/extend` | Extend Invitation |
| `POST` | `/v1/invitations/{invitation_id}/resend` | Resend Invitation |
| `POST` | `/v1/invitations/{token}/attempts` | Start Invited Attempt |
| `POST` | `/v1/invitations/{token}/consent` | Give Invitation Consent |
| `POST` | `/v1/invitations/{token}/extension-requests` | Request More Time |
| `GET` | `/v1/invitations/{token}/landing` | Invitation Landing |
| `POST` | `/v1/invitations/{token}/withdraw` | Withdraw From Process |
| `GET` | `/v1/items` | List Items |
| `POST` | `/v1/items` | Create Item |
| `POST` | `/v1/items/imports` | Import Items |
| `GET` | `/v1/items/imports/{import_id}` | Get Item Import |
| `GET` | `/v1/items/{item_id}` | Get Item |
| `PATCH` | `/v1/items/{item_id}` | Update Item |
| `POST` | `/v1/items/{item_id}/approve` | Approve Item |
| `POST` | `/v1/items/{item_id}/bias-lint` | Bias Lint Item |
| `POST` | `/v1/items/{item_id}/reject` | Reject Item |
| `POST` | `/v1/items/{item_id}/rescore` | Rescore Item |
| `POST` | `/v1/items/{item_id}/retire` | Retire Item |
| `GET` | `/v1/items/{item_id}/stats` | Item Stats |
| `POST` | `/v1/items/{item_id}/submit-review` | Submit Item For Review |
| `GET` | `/v1/languages` | List Languages |
| `GET` | `/v1/me` | Whoami |
| `GET` | `/v1/me/attempts` | My Attempts |
| `GET` | `/v1/me/badges` | List My Badges Http |
| `DELETE` | `/v1/me/badges/{badge_id}` | Delete My Badge |
| `PATCH` | `/v1/me/badges/{badge_id}` | Update My Badge |
| `GET` | `/v1/me/badges/{badge_id}/image.png` | Badge Image Png |
| `GET` | `/v1/me/badges/{badge_id}/linkedin` | Badge Linkedin |
| `GET` | `/v1/me/badges/{badge_id}/qr.svg` | Badge Qr |
| `POST` | `/v1/me/badges/{badge_id}/renewals` | Renew Badge |
| `GET` | `/v1/me/entitlements` | My Entitlements |
| `GET` | `/v1/me/export` | Export My Data |
| `GET` | `/v1/me/progress` | My Progress |
| `GET` | `/v1/me/settings` | Get My Settings |
| `PATCH` | `/v1/me/settings` | Update My Settings |
| `GET` | `/v1/ops/accommodations` | List Accommodations |
| `POST` | `/v1/ops/accommodations/{accommodation_id}/decision` | Decide Accommodation |
| `POST` | `/v1/ops/attempts/{attempt_id}/void` | Void Attempt |
| `GET` | `/v1/ops/calibration` | List Calibration |
| `POST` | `/v1/ops/calibration/{item_id}/apply` | Apply Calibration |
| `GET` | `/v1/ops/item-reports` | List Item Reports |
| `POST` | `/v1/ops/item-reports/{report_id}/resolve` | Resolve Item Report |
| `POST` | `/v1/ops/items` | Create Library Item |
| `GET` | `/v1/ops/leak-alerts` | Leak Alerts |
| `GET` | `/v1/ops/tests` | List Library Tests |
| `POST` | `/v1/ops/tests` | Create Library Test |
| `PATCH` | `/v1/ops/tests/{test_id}` | Update Library Test |
| `POST` | `/v1/ops/tests/{test_id}/cut-scores` | Set Cut Score |
| `GET` | `/v1/org/member-roles` | List Member Roles |
| `POST` | `/v1/org/member-roles` | Grant Member Role |
| `DELETE` | `/v1/org/member-roles/{user_id}/{role}` | Revoke Member Role |
| `GET` | `/v1/org/settings` | Get Org Settings |
| `PATCH` | `/v1/org/settings` | Update Org Settings |
| `GET` | `/v1/org/usage` | Org Usage |
| `POST` | `/v1/practice-attempts` | Start Practice Attempt |
| `DELETE` | `/v1/public-links/{link_id}` | Close Public Link |
| `POST` | `/v1/public-links/{token}/attempts` | Start From Public Link |
| `GET` | `/v1/public-links/{token}/captcha` | Public Link Captcha |
| `POST` | `/v1/public-links/{token}/otp` | Send Public Link Code |
| `GET` | `/v1/review-tasks` | List Review Tasks |
| `GET` | `/v1/review-tasks/{task_id}` | Get Review Task |
| `POST` | `/v1/review-tasks/{task_id}/claim` | Claim Task |
| `POST` | `/v1/review-tasks/{task_id}/release` | Release Task |
| `GET` | `/v1/role-templates` | List Role Templates |
| `GET` | `/v1/role-templates/{template_id}` | Get Role Template |
| `GET` | `/v1/status-lists/{list_id}` | Get Status List |
| `GET` | `/v1/tests` | List Tests |
| `GET` | `/v1/tests/{slug}` | Get Test |
| `GET` | `/v1/tests/{slug}/sample` | Sample Questions |
| `GET` | `/v1/webhooks` | List Webhooks |
| `POST` | `/v1/webhooks` | Create Webhook |
| `DELETE` | `/v1/webhooks/{webhook_id}` | Delete Webhook |
| `GET` | `/v1/webhooks/{webhook_id}/deliveries` | Webhook Deliveries |
| `POST` | `/v1/webhooks/{webhook_id}/test` | Test Webhook |

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md)
