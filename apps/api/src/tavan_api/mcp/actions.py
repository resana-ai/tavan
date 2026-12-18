"""What a person does in Tavan's pages, for the assistant: one line, one tool (``registry.py``).

``COVERED`` and ``NO_TOOL`` name the other routes; ``tests/unit/test_agent_actions.py`` compares the
three lists with the API, and docs/agent-actions.md is printed from here by
``python -m tavan_api.mcp.actions``.
"""

from tavan_api.mcp import Authority
from tavan_api.mcp.registry import Action, table
from tavan_api.security import ASSISTANT_SCOPES

READ, WRITE, OUTWARD, CRITICAL = Authority
# no tool returns a candidate's contact, an address that is a key, or a one-time code
HIDDEN = frozenset({"contact", "phone", "email", "token", "code_plain", "payment_url", "secret"})

MINE, BADGES_R, BADGES_W = "tavan.attempts:write", "tavan.badges:read", "tavan.badges:write"
TESTS_R, TESTS_W = "tavan.assessments:read", "tavan.assessments:write"
INVITES, RESULTS = "tavan.invitations:write", "tavan.results:read"
ITEMS, REVIEWS, ORG = "tavan.items:write", "tavan.reviews:write", "tavan.org:admin"

# the route then refuses a question that was published or that a test uses
DRAFT = (("x-tavan-draft-only", "true"),)
TEST, TESTS = "/org/assessments/{assessment_id}", "/org/assessments"
BANK, REVIEW, WALLET = "/org/items", "/org/review", "/me/badges"

ACTIONS = (
    # the catalogue and a person's own tests
    Action("search_tests", READ, TESTS_R, "GET /tests", "/tests", "Search the skill tests by skill, level, language or length.", row="/tests/{slug}"),
    Action("get_test", READ, TESTS_R, "GET /tests/{slug}", "/tests/{slug}", "Read what a skill test covers, how long it takes and what a badge costs."),
    Action("get_sample_questions", READ, TESTS_R, "GET /tests/{slug}/sample", "/tests/{slug}", "Show sample questions of a skill test. They are never part of a real test."),
    Action("list_role_templates", READ, TESTS_R, "GET /role-templates", TESTS + "/new", "List ready assessments for a job role."),
    Action("get_role_template", READ, TESTS_R, "GET /role-templates/{template_id}", TESTS + "/new", "Read which tests a ready assessment for a role has."),
    Action("list_programming_languages", READ, TESTS_R, "GET /languages", "/tests", "List the programming languages a coding question can be answered in."),
    Action("start_practice_test", CRITICAL, MINE, "POST /practice-attempts", "/practice/{test}", "Start a practice test. The person starts and answers it themselves."),
    Action("start_badge_exam", CRITICAL, MINE, "POST /badge-exams/{test_id}/attempts", "/tests", "Start the exam for a skill badge. The person starts and answers it themselves."),
    Action("buy_badge_exam", CRITICAL, MINE, "POST /badge-exams/{test_id}/checkout", "/tests", "Pay for the exam for a skill badge."),
    Action("list_my_attempts", READ, MINE, "GET /me/attempts", "/me/attempts", "List the tests the person took and their results.", row="/me/attempts/{id}"),
    Action("get_my_progress", READ, MINE, "GET /me/progress", "/me/progress", "Show how the person's skills changed over their practice tests."),
    Action("get_my_exam_credits", READ, MINE, "GET /me/entitlements", "/me/settings", "See which badge exams the person has paid for or may still take."),
    Action("appeal_my_result", OUTWARD, MINE, "POST /attempts/{attempt_id}/appeals", "/me/attempts/{attempt_id}", "Object to the score or to an integrity decision of the person's own test. A person looks at it."),
    Action("explain_integrity_flag", OUTWARD, MINE, "POST /integrity-reports/{attempt_id}/candidate-statements", "/me/attempts/{attempt_id}", "Send the person's own explanation about an integrity note on their test."),
    Action("get_my_settings", READ, MINE, "GET /me/settings", "/me/settings", "Read the person's practice, badge and message settings."),
    Action("update_my_settings", WRITE, MINE, "PATCH /me/settings", "/me/settings", "Change practice feedback, notices, language or whether new badges are public.", undo="update_my_settings with the values in 'before'"),
    Action("export_my_data", CRITICAL, MINE, "GET /me/export", "/me/settings", "Download everything Tavan keeps about the person. The file is taken on the page."),
    # badges
    Action("update_my_badge", CRITICAL, BADGES_W, "PATCH /me/badges/{badge_id}", WALLET, "Make a skill badge public or private, or change its place on the profile.", undo="update_my_badge with the earlier value", after_yes=True),
    Action("get_badge_linkedin_link", READ, BADGES_R, "GET /me/badges/{badge_id}/linkedin", WALLET, "Get the address that adds a skill badge to a LinkedIn profile."),
    Action("renew_badge", CRITICAL, BADGES_W, "POST /me/badges/{badge_id}/renewals", WALLET, "Renew a skill badge that expires. The person takes the exam again."),
    Action("delete_my_badge", CRITICAL, BADGES_W, "DELETE /me/badges/{badge_id}", WALLET, "Delete a skill badge for good."),
    Action("verify_badge", READ, BADGES_R, "POST /badges/verify", "/b/{badge_id}", "Check whether a skill badge is genuine and still valid."),
    # an employer's assessments
    Action("get_assessment", READ, TESTS_R, "GET /assessments/{assessment_id}", TEST, "Read an assessment: its tests, time, rules and state."),
    Action("suggest_assessment_from_job", READ, TESTS_W, "POST /assessments/from-job", TESTS + "/new", "Suggest which skill tests fit the text of a job ad. Nothing is saved."),
    Action("update_assessment", WRITE, TESTS_W, "PATCH /assessments/{assessment_id}", TEST, "Edit an assessment: title, tests or rules.", undo="update_assessment with the values in 'before'"),
    Action("publish_assessment", OUTWARD, TESTS_W, "POST /assessments/{assessment_id}/publish", TEST, "Publish an assessment, so that candidates can be invited.", undo="archive_assessment"),
    Action("archive_assessment", OUTWARD, TESTS_W, "POST /assessments/{assessment_id}/archive", TEST, "Close and archive an assessment. Nobody new can be invited.", undo="duplicate_assessment"),
    Action("duplicate_assessment", WRITE, TESTS_W, "POST /assessments/{assessment_id}/duplicate", TEST, "Copy an assessment as a new draft.", undo="delete the draft on the page"),
    Action("delete_assessment", CRITICAL, TESTS_W, "DELETE /assessments/{assessment_id}", TEST, "Delete an assessment for good."),
    Action("draft_test_questions", WRITE, ITEMS, "POST /assessments/{assessment_id}/ai-drafts", TEST, "Draft own test questions with AI for a skill. A person reviews each before it is used.", undo="retire_question"),
    Action("get_assessment_statistics", READ, RESULTS, "GET /assessments/{assessment_id}/stats", TEST, "See how many candidates started and finished an assessment and how the scores are spread."),
    # invitations
    Action("list_test_invitations", READ, TESTS_R, "GET /assessments/{assessment_id}/invitations", TEST, "List the candidates invited to an assessment and how far they are."),
    Action("get_test_invitation", READ, TESTS_R, "GET /invitations/{invitation_id}", TESTS, "Read one invitation to an assessment: state, deadline and messages."),
    Action("resend_test_invitation", OUTWARD, INVITES, "POST /invitations/{invitation_id}/resend", TESTS, "Send an invitation to an assessment again."),
    Action("extend_test_deadline", OUTWARD, INVITES, "POST /invitations/{invitation_id}/extend", TESTS, "Give a candidate more time to start an assessment."),
    Action("cancel_test_invitation", OUTWARD, INVITES, "POST /invitations/{invitation_id}/cancel", TESTS, "Cancel an invitation to an assessment. Its link stops working."),
    Action("list_extension_requests", READ, TESTS_R, "GET /assessments/{assessment_id}/extension-requests", TEST, "List candidates who asked for more time."),
    Action("answer_extension_request", OUTWARD, INVITES, "POST /extension-requests/{request_id}/decision", TESTS, "Accept or refuse a candidate's request for more time."),
    Action("list_public_test_links", READ, TESTS_R, "GET /assessments/{assessment_id}/public-links", TEST, "List the public links of an assessment and how often they were used."),
    Action("create_public_test_link", OUTWARD, INVITES, "POST /assessments/{assessment_id}/public-links", TEST, "Make a public link to an assessment for a job ad. Anybody with it can take the test. max_attempts and expires_at: ask the person; null means no limit.", undo="close_public_test_link", must=("max_attempts", "expires_at")),
    Action("close_public_test_link", OUTWARD, INVITES, "DELETE /public-links/{link_id}", TESTS, "Close a public link to an assessment."),
    # results
    Action("list_assessment_results", READ, RESULTS, "GET /assessments/{assessment_id}/results", TEST + "/results", "List the results of the candidates of an assessment.", row="/org/attempts/{id}"),
    Action("compare_test_results", READ, RESULTS, "POST /assessments/{assessment_id}/comparisons", TEST + "/results", "Compare the test results of several candidates side by side."),
    Action("get_candidate_test_report", READ, RESULTS, "GET /attempts/{attempt_id}/report", "/org/attempts/{attempt_id}", "Read a candidate's test report: skills, scores and integrity notes."),
    Action("get_candidate_code", READ, RESULTS, "GET /attempts/{attempt_id}/report/code", "/org/attempts/{attempt_id}", "Read the code a candidate wrote in a test."),
    Action("find_test_result", READ, RESULTS, "GET /attempts/by-ref", TESTS, "Find a candidate's test result by the reference of the hiring product."),
    Action("export_test_results", CRITICAL, RESULTS, "POST /assessments/{assessment_id}/results/exports", TEST + "/results", "Export the results of an assessment to a file. The person downloads it on the page."),
    # the company's own questions
    Action("list_questions", READ, ITEMS, "GET /items", BANK, "List the company's own test questions."),
    Action("get_question", READ, ITEMS, "GET /items/{item_id}", BANK, "Read one of the company's own test questions."),
    Action("create_question", WRITE, ITEMS, "POST /items", BANK, "Write a new test question as a draft.", undo="retire_question"),
    Action("update_draft_question", WRITE, ITEMS, "PATCH /items/{item_id}", BANK, "Edit a draft test question that no test uses yet. Any other question: update_question.", undo="update_draft_question with the values in 'before'", headers=DRAFT),
    Action("update_question", CRITICAL, ITEMS, "PATCH /items/{item_id}", BANK, "Edit a test question that was published or that a test uses.", undo="update_question with the values in 'before'", after_yes=True),
    Action("send_question_to_review", CRITICAL, ITEMS, "POST /items/{item_id}/submit-review", BANK, "Send a test question to a colleague for review.", after_yes=True),
    Action("approve_question", CRITICAL, REVIEWS, "POST /items/{item_id}/approve", BANK, "Approve a test question for use. A person reads and approves it."),
    Action("reject_question", OUTWARD, REVIEWS, "POST /items/{item_id}/reject", BANK, "Send a test question back to its author with a reason."),
    Action("retire_question", CRITICAL, ITEMS, "POST /items/{item_id}/retire", BANK, "Stop using a test question in new tests.", undo="create_question with the same text", after_yes=True),
    Action("check_draft_question_for_bias", WRITE, ITEMS, "POST /items/{item_id}/bias-lint", BANK, "Check a draft test question that no test uses yet for unfair or unclear wording. Any other question: check_question_for_bias.", undo="nothing to undo: only notes are added", headers=DRAFT),
    Action("check_question_for_bias", CRITICAL, ITEMS, "POST /items/{item_id}/bias-lint", BANK, "Check a published or used test question for unfair or unclear wording and note what was found.", undo="nothing to undo: only notes are added", after_yes=True),
    Action("get_question_statistics", READ, ITEMS, "GET /items/{item_id}/stats", BANK, "See how hard a test question is and how well it separates candidates."),
    Action("rescore_question", CRITICAL, ITEMS, "POST /items/{item_id}/rescore", BANK, "Score all answers to a question again after its key was corrected. It changes candidates' results."),
    # reviews by people
    Action("list_grading_tasks", READ, REVIEWS, "GET /review-tasks", REVIEW, "List answers, appeals and integrity notes that wait for a person."),
    Action("get_grading_task", READ, REVIEWS, "GET /review-tasks/{task_id}", REVIEW, "Read one answer, appeal or integrity note that waits for a person."),
    Action("take_grading_task", WRITE, REVIEWS, "POST /review-tasks/{task_id}/claim", REVIEW, "Take a grading task, so that no colleague does it too.", undo="return_grading_task"),
    Action("return_grading_task", WRITE, REVIEWS, "POST /review-tasks/{task_id}/release", REVIEW, "Give a grading task back to the team.", undo="take_grading_task"),
    Action("grade_answer", CRITICAL, REVIEWS, "POST /attempts/{attempt_id}/grades", REVIEW, "Grade a candidate's answer. A person decides the grade on the page."),
    Action("get_integrity_report", READ, RESULTS, "GET /integrity-reports/{attempt_id}", "/org/attempts/{attempt_id}", "Read the integrity notes of a candidate's test."),
    Action("decide_integrity_flag", CRITICAL, REVIEWS, "POST /integrity-reports/{attempt_id}/decisions", "/org/attempts/{attempt_id}", "Decide what an integrity note means for a candidate's result."),
    Action("decide_appeal", CRITICAL, REVIEWS, "POST /appeals/{appeal_id}/decisions", REVIEW, "Decide a candidate's objection to a result."),
    # the company
    Action("get_company_settings", READ, ORG, "GET /org/settings", TESTS, "Read the company's defaults for assessments: deadline, reminders, AI rules, who sees results."),
    Action("update_company_settings", CRITICAL, ORG, "PATCH /org/settings", TESTS, "Change the company's defaults for assessments or who sees results. How long results are kept changes on the page.", undo="update_company_settings with the values in 'before'", without=("retention_months",), after_yes=True),
    Action("get_test_usage", READ, ORG, "GET /org/usage", "/org/settings/billing", "See how many tests the company used this month."),
    Action("list_member_roles", READ, ORG, "GET /org/member-roles", "/org/settings/members", "List who in the company may write, review or see test results."),
    Action("give_member_role", CRITICAL, ORG, "POST /org/member-roles", "/org/settings/members", "Give a colleague a role for assessments."),
    Action("remove_member_role", CRITICAL, ORG, "DELETE /org/member-roles/{user_id}/{role}", "/org/settings/members", "Take a role for assessments away from a colleague."),
)  # fmt: skip

# routes behind the six tools of tools.py, or shown by another tool
COVERED = {
    "GET /assessments": "list_assessments",
    "POST /assessments": "create_assessment",
    "POST /assessments/{assessment_id}/invitations": "invite_to_assessment",
    "GET /attempts/{attempt_id}/result": "get_attempt_result",
    "GET /me/badges": "list_my_badges",
    "GET /badges/{badge_id}/page": "verify_badge",
}
_TEST = (
    "a candidate's answers are never written or sent by the assistant: the person takes the test"
)
_START = "starting a test stays with the person"
_KEY = "the candidate's own page, opened by a private address"
_BYTES = "a file from the person's device: it is chosen on the page"
_PICTURE = "raw picture or machine format of a badge, taken from /me/badges"
_DEV = "developer settings"
_STAFF = "Resana staff only: a person does it"
_SOHBAT = "address of another product"
NO_TOOL = {
    "GET /me": "the page's own start-up call; core.whoami says who the person is",
    "POST /assessments/{assessment_id}/preview-attempts": _START,
    "POST /assessments/{assessment_id}/invitation-imports": _BYTES,
    "POST /items/imports": _BYTES,
    "GET /items/imports/{import_id}": _BYTES,
    "POST /attempts/resume": _TEST,
    "GET /attempts/{attempt_id}": _TEST,
    "GET /attempts/{attempt_id}/sections/{n}": _TEST,
    "PUT /attempts/{attempt_id}/responses/{item_id}": _TEST,
    "PUT /attempts/{attempt_id}/marks/{item_id}": _TEST,
    "DELETE /attempts/{attempt_id}/marks/{item_id}": _TEST,
    "POST /attempts/{attempt_id}/sections/{n}/close": _TEST,
    "POST /attempts/{attempt_id}/heartbeat": _TEST,
    "POST /attempts/{attempt_id}/events": _TEST,
    "POST /attempts/{attempt_id}/pause": _TEST,
    "POST /attempts/{attempt_id}/resume": _TEST,
    "POST /attempts/{attempt_id}/resume-codes": _TEST,
    "POST /attempts/{attempt_id}/item-reports": _TEST,
    "POST /attempts/{attempt_id}/submit": _TEST,
    "POST /attempts/{attempt_id}/accommodations": _TEST,
    "POST /attempts/{attempt_id}/runs": _TEST,
    "GET /attempts/{attempt_id}/runs/{run_id}": _TEST,
    "GET /attempts/{attempt_id}/feedback/{item_id}": _TEST,
    "GET /attempts/{attempt_id}/stream": _TEST,
    "GET /invitations/{token}/landing": _KEY,
    "POST /invitations/{token}/consent": _KEY,
    "POST /invitations/{token}/extension-requests": _KEY,
    "POST /invitations/{token}/withdraw": _KEY,
    "POST /invitations/{token}/attempts": _START,
    "GET /public-links/{token}/captcha": _KEY,
    "POST /public-links/{token}/otp": _KEY,
    "POST /public-links/{token}/attempts": _START,
    "GET /badges/{badge_id}": _PICTURE,
    "GET /status-lists/{list_id}": _PICTURE,
    "GET /me/badges/{badge_id}/image.png": _PICTURE,
    "GET /badges/{badge_id}/image.png": _PICTURE,
    "GET /me/badges/{badge_id}/qr.svg": _PICTURE,
    "POST /dev/credits": "test help, off in production",
    "POST /webhooks": _DEV,
    "GET /webhooks": _DEV,
    "DELETE /webhooks/{webhook_id}": _DEV,
    "POST /webhooks/{webhook_id}/test": _DEV,
    "GET /webhooks/{webhook_id}/deliveries": _DEV,
    "GET /ops/tests": _STAFF,
    "POST /ops/tests": _STAFF,
    "PATCH /ops/tests/{test_id}": _STAFF,
    "POST /ops/tests/{test_id}/cut-scores": _STAFF,
    "GET /ops/tests/{test_id}/review": _STAFF,
    "POST /ops/tests/{test_id}/review": _STAFF,
    "POST /ops/items": _STAFF,
    "GET /ops/calibration": _STAFF,
    "POST /ops/calibration/{item_id}/apply": _STAFF,
    "GET /ops/item-reports": _STAFF,
    "POST /ops/item-reports/{report_id}/resolve": _STAFF,
    "GET /ops/accommodations": _STAFF,
    "POST /ops/accommodations/{accommodation_id}/decision": _STAFF,
    "POST /ops/attempts/{attempt_id}/void": _STAFF,
    "GET /ops/leak-alerts": _STAFF,
    "POST /badges/{badge_id}/revoke": _STAFF,
    "POST /integrations/sohbat/runs": _SOHBAT,
    "GET /integrations/sohbat/runs/{run_id}": _SOHBAT,
}
# Scopes that no agent has yet: these tools answer "Missing scope" until the user allows the rows in
# reports/access-changes.md; then set ``agent: true`` in product.yaml and take the scope out here.
WAITING = frozenset({MINE, REVIEWS})

# Open to Resana's own assistant alone (the owner's yes of 24 December 2026): these scopes, and
# these tools of routes that otherwise answer only a person.
OURS: frozenset[str] = ASSISTANT_SCOPES | frozenset(
    {
        "get_company_settings",
        "update_company_settings",
    }
)

# Not part of that yes, or a route that answers only a person: an agent gets the page and what to
# fill in there, until the owner allows it (a row in reports/access-changes.md).
PERSON: frozenset[str] = frozenset(
    {
        "list_member_roles",
        "get_test_usage",
        "list_grading_tasks",
        "get_grading_task",
        "take_grading_task",
        "return_grading_task",
    }
)


def document() -> str:
    from tavan_api.mcp.tools import CATALOG

    classes = {name: authority.value for name, (authority, _) in CATALOG.items()}
    return table("Tavan", ACTIONS, COVERED, NO_TOOL, classes, PERSON, OURS)


if __name__ == "__main__":
    import sys

    sys.stdout.write(document())
