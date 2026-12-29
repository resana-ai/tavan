# Integrity review backlog

**What it means.** Integrity flags or appeals are close to their deadline (72 h for badge exams, 5 working days for employers).

**Check.**

The review queue (`/ops/integrity`, `/org/review`); `review_deadlines` job notifications and `escalated` tasks.

**Fix.**

- Assign a second reviewer; an appeal is decided by someone other than the first reviewer.
- A flag never changes a score or status without a decision. If the backlog is a system problem, `void` (free retake) is the right decision, not `confirmed_violation`.
