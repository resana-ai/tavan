# توان · رابط‌ها

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md) · [English](../en/interfaces.md)

با هسته، آزمون‌ها و دورهای مصاحبهٔ صحبت را کنار هم ببینید. زمان را در وقت هماهنگ و نظر بازبین را جدا از پاسخ متقاضی ثبت کنید.

<p align="center"><img src="../figures/connections.svg" alt="اتصال و تبادل رویداد" width="496"></p>

برای هر درخواست از نشانی سرویس همان محیط و توکن مختص مخاطب آن استفاده کنید. الگوی مسیر را با شناسهٔ پروندهٔ مجاز پر کنید. روش، پارامترها و پاسخ را در مرجع تعاملی بخوانید.

[مرجع تعاملی](../../../apps/web/public/reference/index.html) · [اتصال‌ها](../../explore.html?lang=fa#connections) · [فیلتر ابزارها](../../explore.html?lang=fa#tools)

## دامنه‌های دسترسی

خط تیره یعنی این ویژگی در شرح عمومی آن دامنه ثبت نشده است. مجوز مؤثر را در نشست جاری بررسی کنید.

| دامنه | کاربرد | دستیار | فقط کارکنان |
| --- | --- | --- | --- |
| `tavan.attempts:write` | مدیریت آزمون‌های خودت | — | — |
| `tavan.badges:read` | دیدن نشان‌های خودت | بله | — |
| `tavan.badges:write` | مدیریت نشان‌های خودت | بله | — |
| `tavan.assessments:read` | دیدن آزمون‌های سازمان | بله | — |
| `tavan.assessments:write` | مدیریت آزمون‌های سازمان | بله | — |
| `tavan.invitations:write` | مدیریت دعوت‌های آزمون | بله | — |
| `tavan.results:read` | دیدن نتایج و گزارش متقاضی‌ها | بله | — |
| `tavan.items:write` | مدیریت بانک سؤال سازمان | بله | — |
| `tavan.reviews:write` | مدیریت نمره‌ی تشریحی، تصمیم سلامت آزمون و اعتراض | — | — |
| `tavan.sandbox:write` | مدیریت اجرای کد | بله | — |
| `tavan.org:admin` | مدیریت کامل تنظیمات، کلید API و وب‌هوک توان | بله | — |
| `tavan.ops` | عملیات کارشناسان توان: آزمون‌های آماده، سختی سؤال‌ها، زمان اضافه | — | بله |

## ابزارهای MCP

<p align="center"><img src="../figures/tools.svg" alt="گردش کار و ابزارها" width="496"></p>

ردیف‌ها کلاس هر ابزار را نشان می‌دهند. برای هر تغییر ابتدا سیاست همان ابزار و مراحل تأیید را بخوانید.

| ابزار | نوع | نیاز به فعال‌سازی در مرجع |
| --- | --- | --- |
| `tavan.approve_question` | `critical` | خیر |
| `tavan.buy_badge_exam` | `critical` | خیر |
| `tavan.check_question_for_bias` | `critical` | خیر |
| `tavan.decide_appeal` | `critical` | خیر |
| `tavan.decide_integrity_flag` | `critical` | خیر |
| `tavan.delete_assessment` | `critical` | خیر |
| `tavan.delete_my_badge` | `critical` | خیر |
| `tavan.export_my_data` | `critical` | خیر |
| `tavan.export_test_results` | `critical` | خیر |
| `tavan.give_member_role` | `critical` | خیر |
| `tavan.grade_answer` | `critical` | خیر |
| `tavan.remove_member_role` | `critical` | خیر |
| `tavan.renew_badge` | `critical` | خیر |
| `tavan.rescore_question` | `critical` | خیر |
| `tavan.retire_question` | `critical` | خیر |
| `tavan.send_question_to_review` | `critical` | خیر |
| `tavan.start_badge_exam` | `critical` | خیر |
| `tavan.start_practice_test` | `critical` | خیر |
| `tavan.update_company_settings` | `critical` | خیر |
| `tavan.update_my_badge` | `critical` | خیر |
| `tavan.update_question` | `critical` | خیر |
| `tavan.answer_extension_request` | `outward` | خیر |
| `tavan.appeal_my_result` | `outward` | خیر |
| `tavan.archive_assessment` | `outward` | خیر |
| `tavan.cancel_test_invitation` | `outward` | خیر |
| `tavan.close_public_test_link` | `outward` | خیر |
| `tavan.create_public_test_link` | `outward` | خیر |
| `tavan.explain_integrity_flag` | `outward` | خیر |
| `tavan.extend_test_deadline` | `outward` | خیر |
| `tavan.invite_to_assessment` | `outward` | خیر |
| `tavan.publish_assessment` | `outward` | خیر |
| `tavan.reject_question` | `outward` | خیر |
| `tavan.resend_test_invitation` | `outward` | خیر |
| `tavan.compare_test_results` | `read` | خیر |
| `tavan.find_test_result` | `read` | خیر |
| `tavan.get_assessment` | `read` | خیر |
| `tavan.get_assessment_statistics` | `read` | خیر |
| `tavan.get_attempt_result` | `read` | خیر |
| `tavan.get_badge_linkedin_link` | `read` | خیر |
| `tavan.get_candidate_code` | `read` | خیر |
| `tavan.get_candidate_test_report` | `read` | خیر |
| `tavan.get_company_settings` | `read` | خیر |
| `tavan.get_grading_task` | `read` | خیر |
| `tavan.get_integrity_report` | `read` | خیر |
| `tavan.get_my_exam_credits` | `read` | خیر |
| `tavan.get_my_progress` | `read` | خیر |
| `tavan.get_my_settings` | `read` | خیر |
| `tavan.get_question` | `read` | خیر |
| `tavan.get_question_statistics` | `read` | خیر |
| `tavan.get_role_template` | `read` | خیر |
| `tavan.get_sample_questions` | `read` | خیر |
| `tavan.get_test` | `read` | خیر |
| `tavan.get_test_invitation` | `read` | خیر |
| `tavan.get_test_usage` | `read` | خیر |
| `tavan.list_assessment_results` | `read` | خیر |
| `tavan.list_assessments` | `read` | خیر |
| `tavan.list_extension_requests` | `read` | خیر |
| `tavan.list_grading_tasks` | `read` | خیر |
| `tavan.list_member_roles` | `read` | خیر |
| `tavan.list_my_attempts` | `read` | خیر |
| `tavan.list_my_badges` | `read` | خیر |
| `tavan.list_programming_languages` | `read` | خیر |
| `tavan.list_public_test_links` | `read` | خیر |
| `tavan.list_questions` | `read` | خیر |
| `tavan.list_role_templates` | `read` | خیر |
| `tavan.list_test_invitations` | `read` | خیر |
| `tavan.search_records` | `read` | خیر |
| `tavan.search_tests` | `read` | خیر |
| `tavan.suggest_assessment_from_job` | `read` | خیر |
| `tavan.verify_badge` | `read` | خیر |
| `tavan.check_draft_question_for_bias` | `write` | خیر |
| `tavan.create_assessment` | `write` | خیر |
| `tavan.create_question` | `write` | خیر |
| `tavan.draft_test_questions` | `write` | خیر |
| `tavan.duplicate_assessment` | `write` | خیر |
| `tavan.return_grading_task` | `write` | خیر |
| `tavan.run_code_snippet` | `write` | بله |
| `tavan.take_grading_task` | `write` | خیر |
| `tavan.update_assessment` | `write` | خیر |
| `tavan.update_draft_question` | `write` | خیر |
| `tavan.update_my_settings` | `write` | خیر |

## رویدادها

| مسیر | نام‌های ثبت‌شده |
| --- | --- |
| انتشار | `tavan.invitation.status_changed`, `tavan.attempt.completed`, `tavan.attempt.scored`, `tavan.badge.issued`, `tavan.badge.revoked` |
| مصرف | `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked`, `core.entitlement.changed`, `core.org.closed`, `core.member.removed`, `core.product.installed`, `core.product.uninstalled`, `core.message.failed`, `core.message.delivered`, `core.approval.decided` |
| وب‌هوک | — |

پیش از تکرار تحویل، شناسهٔ رویداد و وضعیت مقصد را با هم ببینید. مشخصات یک رویداد به معنای وجود اتصال فعال در محیط شما نیست.

## عملیات HTTP

| روش | مسیر | عنوان در قرارداد |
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

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md)
