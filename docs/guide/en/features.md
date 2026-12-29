# Tavan · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

Build a short assessment from a job brief. Inspect every question, time allowance and scoring rule in the candidate view. Follow an attempt into the human review queue before comparing results.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Compare assessment plans](features.md#topic-compare-plans) | Recruiters open Assessments → Compare plans in the hiring workspace. |
| [Turn a job brief into a draft](features.md#topic-job-brief) | Recruiters use Import a job brief in Assessments → Compare plans. |
| [Preview and publish](features.md#topic-publish-assessment) | A recruiter opens a draft from Assessments. |
| [Invite candidates](features.md#topic-invite-candidates) | Recruiters open a published assessment and select Invite. |
| [Compare results](features.md#topic-compare-results) | Workspace members with results access open Assessments → an assessment → Results. |
| [Review a written answer](features.md#topic-review-queue) | Authorized reviewers open the Review queue and filter by Essay grade. |
| [Plan your next practice](features.md#topic-practice-progress) | A signed-in learner opens the test catalogue and chooses a test. |
| [Continue an attempt](features.md#topic-resume-attempt) | A candidate with an unfinished test opens My attempts and selects the attempt. |
| [Control badge visibility](features.md#topic-badge-privacy) | Badge holders open My badges after passing a badge exam. |
| [Assign reviewers and authors](features.md#topic-workspace-roles) | Workspace administrators open Settings → Members and Tavan roles. |
| [Plan time and badge fees](features.md#topic-badge-study-plan) | A learner opens the public Tests catalogue and finds relevant tests. |

![Tavan](../../images/workspace.png)

Tavan keeps the assessment, invitations and attempts together. Review answers and grading notes before using a score. Code execution requires separate activation.

<a id="topic-compare-plans"></a>

## Compare assessment plans

<p align="center"><img src="../figures/guide-compare-plans.svg" alt="Compare assessment plans" width="496"></p>

Recruiters open Assessments → Compare plans in the hiring workspace.

### Steps

1. Choose a role template or a saved assessment.
2. Set 5–180 minutes and 1–10 tests.
3. Compare the reference, suggestion and your draft, then apply a suggestion or choose tests manually.

### Worked example

Rana compares a data analyst template with her draft. She allows 35 minutes and two tests, then checks whether both SQL and reasoning are covered.

If reasoning is missing, increase only the time limit to 45 minutes and compare the suggested tests again. Keep the draft unchanged until the skills fit.

### Check the result

The suggestion covers distinct skills within the limits. Review missing skills, coding requirements and question count. Custom and unavailable parts cannot be copied.

> **Field note**
>
> If a skill is missing from the suggested plan, check whether your time or test limit leaves room for it. Adjust one limit and compare again.

### Related API operations and tools

- [`GET /v1/role-templates/{template_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Frole-templates%2F%7Btemplate_id%7D)
- [`GET /v1/assessments/{assessment_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fassessments%2F%7Bassessment_id%7D)
- [`tavan.get_role_template`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.get_role_template)
- [`tavan.get_assessment`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.get_assessment)

[Interactive chapter](../../explore.html?lang=en#guide/compare-plans) · [All features](features.md)

<a id="topic-job-brief"></a>

## Turn a job brief into a draft

<p align="center"><img src="../figures/guide-job-brief.svg" alt="Turn a job brief into a draft" width="496"></p>

Recruiters use Import a job brief in Assessments → Compare plans.

### Steps

1. Paste 20–20,000 characters or load a TXT or Markdown file.
2. Remove personal details and select Suggest tests.
3. Review the matches, adjust their order, enter a new title and save as draft.

### Worked example

The support lead role involves prioritizing tickets and writing clear replies. Parsa puts these two tasks in the brief and leaves out the company history.

For each suggested test, identify which of those two tasks it measures. Replace a programming test if neither task requires coding.

### Check the result

Only an explicit request sends the brief to Resana. Keyword matching works without AI. Saving creates a separate draft and sends no invitations. Refresh if test versions changed.

> **Field note**
>
> If suggestions include unrelated tests, remove company background and keep the role’s day-to-day tasks and required skills.

### Related API operations and tools

- [`POST /v1/assessments/from-job`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2Ffrom-job)
- [`GET /v1/tests/{slug}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Ftests%2F%7Bslug%7D)
- [`tavan.suggest_assessment_from_job`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.suggest_assessment_from_job)
- [`tavan.get_test`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.get_test)

[Interactive chapter](../../explore.html?lang=en#guide/job-brief) · [All features](features.md)

<a id="topic-publish-assessment"></a>

## Preview and publish

<p align="center"><img src="../figures/guide-publish-assessment.svg" alt="Preview and publish" width="496"></p>

A recruiter opens a draft from Assessments.

### Steps

1. Review the parts, set the deadline in days and reminder intervals in hours, then save settings.
2. Preview as a candidate before confirming publication.

### Worked example

Mona prepares an assessment for store supervisors. She allows five days to finish it and chooses a reminder interval of 24 hours.

Preview the instructions and time limits. After publishing, reopen the assessment and check the five-day deadline before preparing invitations.

### Check the result

Publishing locks the parts and question versions. The deadline and reminders remain editable. Copy to a new version for content changes.

> **Field note**
>
> If reminders arrive earlier than expected, check the units in Settings. The deadline uses days and reminder intervals use hours.

### Related API operations and tools

- [`POST /v1/assessments/{assessment_id}/preview-attempts`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fpreview-attempts)
- [`POST /v1/assessments/{assessment_id}/publish`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fpublish)
- [`GET /v1/assessments/{assessment_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fassessments%2F%7Bassessment_id%7D)
- [`tavan.publish_assessment`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=outward+tavan.publish_assessment)
- [`tavan.get_assessment`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.get_assessment)

[Interactive chapter](../../explore.html?lang=en#guide/publish-assessment) · [All features](features.md)

<a id="topic-invite-candidates"></a>

## Invite candidates

<p align="center"><img src="../figures/guide-invite-candidates.svg" alt="Invite candidates" width="496"></p>

Recruiters open a published assessment and select Invite.

### Steps

1. Choose a delivery channel or Link only.
2. Add one person per line with name, email or mobile and an optional ATS reference.
3. Review the deadline and message before submitting.

### Worked example

For a 65-person cohort, Kaveh prepares a CSV with one row per applicant and their recruiting references. He chooses Link only for the team’s own handoff.

Compare the list with existing active invitations. If someone was already invited, keep their existing invitation and check its deadline.

### Check the result

Use CSV for more than 50 rows. Each candidate can have one active invitation per assessment. Delivery depends on the configured channel.

> **Field note**
>
> If the same person appears twice in your list, check for an existing active invitation before retrying the whole upload.

### Related API operations and tools

- [`POST /v1/assessments/{assessment_id}/invitation-imports`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Finvitation-imports)
- [`tavan.list_test_invitations`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.list_test_invitations)
- [`tavan.get_test_invitation`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.get_test_invitation)

[Interactive chapter](../../explore.html?lang=en#guide/invite-candidates) · [All features](features.md)

<a id="topic-compare-results"></a>

## Compare results

<p align="center"><img src="../figures/guide-compare-results.svg" alt="Compare results" width="496"></p>

Workspace members with results access open Assessments → an assessment → Results.

### Steps

1. Sort by score, time or recency.
2. Select two to five completed attempts and compare sections.
3. Open the individual report for a closer look.

### Worked example

Two designers have completed the same assessment and a third is still answering. Raha chooses the two completed attempts for comparison.

Check that both results belong to the same assessment. Revisit the comparison when the third attempt finishes rather than treating it as zero.

### Check the result

Read score ranges alongside integrity signals and provisional status. Wait for pending reviews before interpreting results. Hiring decisions stay with people.

> **Field note**
>
> If a candidate can’t be selected, verify that their attempt is complete. Select between two and five completed attempts.

### Related API operations and tools

- [`GET /v1/assessments/{assessment_id}/results`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fresults)
- [`POST /v1/assessments/{assessment_id}/comparisons`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fcomparisons)
- [`tavan.list_assessment_results`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.list_assessment_results)
- [`tavan.compare_test_results`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.compare_test_results)

[Interactive chapter](../../explore.html?lang=en#guide/compare-results) · [All features](features.md)

<a id="topic-review-queue"></a>

## Review a written answer

<p align="center"><img src="../figures/guide-review-queue.svg" alt="Review a written answer" width="496"></p>

Authorized reviewers open the Review queue and filter by Essay grade.

### Steps

1. Claim an available task.
2. Read the answer against each criterion, enter the human grade and give a reason for any correction.
3. Save the grade.

### Worked example

Omid takes a written reasoning task, then learns he cannot finish the review today. He releases that task so a colleague can take it.

The released task should be available in the grading queue without a grade from Omid. His colleague can claim it before entering a mark.

### Check the result

An AI suggestion requires human review. Release a claimed task if another reviewer needs to take it.

> **Field note**
>
> If another reviewer can’t pick up an essay you claimed, release the task so it returns to the available queue.

### Related API operations and tools

- [`GET /v1/review-tasks`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Freview-tasks)
- [`POST /v1/review-tasks/{task_id}/claim`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Freview-tasks%2F%7Btask_id%7D%2Fclaim)
- [`POST /v1/review-tasks/{task_id}/release`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Freview-tasks%2F%7Btask_id%7D%2Frelease)
- [`tavan.take_grading_task`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=write+tavan.take_grading_task)
- [`tavan.return_grading_task`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=write+tavan.return_grading_task)

[Interactive chapter](../../explore.html?lang=en#guide/review-queue) · [All features](features.md)

<a id="topic-practice-progress"></a>

## Plan your next practice

<p align="center"><img src="../figures/guide-practice-progress.svg" alt="Plan your next practice" width="496"></p>

A signed-in learner opens the test catalogue and chooses a test.

### Steps

1. Read its sections, allowed tools and recorded signals.
2. Start practice if attempts remain, then revisit My progress after completing a few attempts.

### Worked example

Laleh completes two practice attempts a week apart and opens her history to compare how she did on the same skill.

Both entries should be practice attempts. Before expecting a new badge, check whether Laleh has completed a separate badge exam.

### Check the result

Practice does not change a badge. Your private trend and weak spots from the latest three attempts help you choose what to practise next.

> **Field note**
>
> If a high practice score hasn’t changed your badge, check whether you took the badge exam or a practice attempt.

### Related API operations and tools

- [`POST /v1/practice-attempts`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fpractice-attempts)
- [`GET /v1/me/attempts`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fme%2Fattempts)
- [`GET /v1/me/badges`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fme%2Fbadges)
- [`tavan.list_my_attempts`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.list_my_attempts)
- [`tavan.get_my_progress`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.get_my_progress)

[Interactive chapter](../../explore.html?lang=en#guide/practice-progress) · [All features](features.md)

<a id="topic-resume-attempt"></a>

## Continue an attempt

<p align="center"><img src="../figures/guide-resume-attempt.svg" alt="Continue an attempt" width="496"></p>

A candidate with an unfinished test opens My attempts and selects the attempt.

### Steps

1. Check the current status.
2. Use Continue in the exam player on the device you want to keep using.

### Worked example

Amin needs to move from a laptop to a desktop after question eight. He waits for his answers to sync, then uses the attempt identifier and transfer code on the desktop.

Continue on the second device. Check the saved answers up to question eight and the remaining time before moving on.

### Check the result

Continuing locks the previous device and keeps saved answers. A provisional score can still change during review.

> **Field note**
>
> If your first device is locked after switching, continue on the newer device and check which answers were saved.

### Related API operations and tools

- [`POST /v1/attempts/{attempt_id}/resume-codes`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fattempts%2F%7Battempt_id%7D%2Fresume-codes)
- [`POST /v1/attempts/resume`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=post+%2Fv1%2Fattempts%2Fresume)
- [`GET /v1/attempts/{attempt_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fattempts%2F%7Battempt_id%7D)

[Interactive chapter](../../explore.html?lang=en#guide/resume-attempt) · [All features](features.md)

<a id="topic-badge-privacy"></a>

## Control badge visibility

<p align="center"><img src="../figures/guide-badge-privacy.svg" alt="Control badge visibility" width="496"></p>

Badge holders open My badges after passing a badge exam.

### Steps

1. Choose Public, Link only or Private for the badge.
2. Share the verification link or QR only with the intended recipient.

### Worked example

Tina wants to show a skills badge to one recruiter without listing it publicly. She reviews the difference between Private and Link only.

Anyone with the link could open a link-only badge. If Tina cannot accept that, keep it private. Otherwise verify the shared page before forwarding.

### Check the result

Private closes the verification page. If a recipient cannot open it, check the badge status and visibility before sharing again.

> **Field note**
>
> If a private badge won’t open for the intended recipient, consider Link only. Anyone with that link could see the verification page.

### Related API operations and tools

- [`GET /v1/me/badges`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fme%2Fbadges)
- [`PATCH /v1/me/badges/{badge_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=patch+%2Fv1%2Fme%2Fbadges%2F%7Bbadge_id%7D)
- [`GET /v1/badges/{badge_id}/page`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Fbadges%2F%7Bbadge_id%7D%2Fpage)
- [`tavan.list_my_badges`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.list_my_badges)
- [`tavan.update_my_badge`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=critical+tavan.update_my_badge)

[Interactive chapter](../../explore.html?lang=en#guide/badge-privacy) · [All features](features.md)

<a id="topic-workspace-roles"></a>

## Assign reviewers and authors

<p align="center"><img src="../figures/guide-workspace-roles.svg" alt="Assign reviewers and authors" width="496"></p>

Workspace administrators open Settings → Members and Tavan roles.

### Steps

1. Find the member and check their Resana role.
2. Add Author or Reviewer according to their responsibilities.
3. Remove the grant when it is no longer needed.

### Worked example

An administrator brings Maryam into the support workspace for one week of essay grading. She needs the Reviewer role for this task.

Check that Reviewer appears on Maryam’s row in the intended workspace. After the grading week, remove this assignment without changing her organization role.

### Check the result

Tavan manages these product roles. Organization-wide roles are administered in Resana.

> **Field note**
>
> If an author can’t open the review queue, check their Tavan role in the correct workspace. Author and Reviewer are separate assignments.

### Related API operations and tools

- [`GET /v1/org/member-roles`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Forg%2Fmember-roles)
- [`DELETE /v1/org/member-roles/{user_id}/{role}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=delete+%2Fv1%2Forg%2Fmember-roles%2F%7Buser_id%7D%2F%7Brole%7D)
- [`tavan.list_member_roles`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.list_member_roles)
- [`tavan.remove_member_role`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=critical+tavan.remove_member_role)

[Interactive chapter](../../explore.html?lang=en#guide/workspace-roles) · [All features](features.md)

<a id="topic-badge-study-plan"></a>

## Plan time and badge fees

<p align="center"><img src="../figures/guide-badge-study-plan.svg" alt="Plan time and badge fees" width="496"></p>

A learner opens the public Tests catalogue and finds relevant tests.

### Steps

1. Add tests from the current results and choose a daily time budget.
2. Compare total minutes, question count and badge fees.
3. Remove a test or increase the daily allowance when one sitting is too long.

### Worked example

Hamid has 30 minutes per day and selects tests lasting 15, 25 and 40 minutes. He looks at the plan before committing to any badge exam.

The 40-minute test exceeds a single session. Set aside a longer day or remove that test and download the revised plan. Planning makes no purchase.

### Check the result

Download the plan before changing filters. The estimate does not book an exam or charge a fee.

> **Field note**
>
> If your daily plan is too long, look for a single test that exceeds your time budget. Remove that test or allow a longer session.

### Related API operations and tools

- [`GET /v1/tests/{slug}`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=api&item=get+%2Fv1%2Ftests%2F%7Bslug%7D)
- [`tavan.get_test`](../../../apps/web/public/reference/index.html?lang=en&product=tavan&section=tools&item=read+tavan.get_test)

[Interactive chapter](../../explore.html?lang=en#guide/badge-study-plan) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)
