"""Tavan's RFC 9457 problem types (spec §6 "error codes") with fa/en titles.

``type`` is ``https://tavan.resana.ai/problems/<slug>``; ``code`` is the slug with underscores.
Titles are short and calm: they are read by candidates in the middle of an exam. ``detail`` carries
the specific reason and never accuses anyone.
"""

from typing import Any

from tavan_api.errors import Problem
from tavan_api.i18n import register_titles

TITLES: dict[str, dict[str, str]] = {
    "attempt-deadline-passed": {
        "fa": "زمان این آزمون تمام شده است",
        "en": "The time for this attempt is over",
    },
    "attempt-not-active": {
        "fa": "این آزمون دیگر فعال نیست",
        "en": "This attempt is no longer active",
    },
    "response-version-conflict": {
        "fa": "این پاسخ در جای دیگری عوض شده است",
        "en": "The answer changed elsewhere",
    },
    "device-session-locked": {
        "fa": "این آزمون روی دستگاه دیگری ادامه دارد",
        "en": "This attempt continues on another device",
    },
    "entitlement-required": {
        "fa": "اول باید این آزمون را بخرید",
        "en": "A purchase is required for this exam",
    },
    "retake-cooldown": {
        "fa": "هنوز نمی‌توانید دوباره این آزمون را بدهید",
        "en": "You cannot retake this exam yet",
    },
    "consent-required": {
        "fa": "برای شروع، اجازه بدهید سازمان نتیجه را ببیند",
        "en": "Consent to share the result is required",
    },
    "invitation-expired": {"fa": "مهلت این دعوت تمام شده است", "en": "This invitation has expired"},
    "invitation-cancelled": {"fa": "این دعوت لغو شده است", "en": "This invitation was cancelled"},
    "public-link-closed": {"fa": "این لینک بسته شده است", "en": "This link is closed"},
    "run-limit-exceeded": {
        "fa": "دفعه‌های اجرای کد تمام شده است",
        "en": "The run limit was reached",
    },
    "sandbox-unavailable": {
        "fa": "الان نمی‌توانیم کد را اجرا کنیم؛ زمان شما متوقف است",
        "en": "Running code is temporarily unavailable; your timer is paused",
    },
    "code-questions-off": {
        "fa": "این آزمون سؤال کدنویسی دارد و اجرای کد اینجا روشن نیست؛ بخش‌های کدنویسی را بردارید",
        "en": "This test has a code question and running code is not switched on here; "
        "take the parts with code out",
    },
    "code-test-not-open": {
        "fa": "این آزمون سؤال کدنویسی دارد و فعلاً شروع نمی‌شود؛ زمان شما شروع نشده است",
        "en": "This test has a code question and cannot start for now; your time has not started",
    },
    "code-runs-off": {
        "fa": "اجرای نمونه روشن نیست؛ کد شما ذخیره و بعداً بررسی می‌شود. زمان آزمون ادامه دارد",
        "en": "Sample runs are not switched on; your code is saved and judged later. "
        "The time of the test goes on",
    },
    "assessment-locked": {
        "fa": "آزمون منتشر شده و عوض نمی‌شود؛ یک نسخه‌ی جدید بسازید",
        "en": "A published assessment cannot change; duplicate it",
    },
    "question-in-use": {
        "fa": "این سؤال منتشر شده، در انتظار بررسی است یا در آزمونی آمده است",
        "en": "The question was published, waits for review or is in a test",
    },
    "reviewer-is-author": {
        "fa": "کسی که سؤال را نوشته نمی‌تواند خودش آن را بررسی کند",
        "en": "The reviewer cannot be the author",
    },
    "quota-exceeded": {"fa": "از پلنتان چیزی باقی نمانده است", "en": "The plan's quota is used up"},
    "badge-not-active": {"fa": "این نشان فعال نیست", "en": "This badge is not active"},
    "assessment-not-active": {
        "fa": "این آزمون هنوز منتشر نشده یا بسته شده است",
        "en": "The assessment is not active",
    },
    "invalid-component": {"fa": "یکی از بخش‌های آزمون درست نیست", "en": "A component is not valid"},
    "invalid-transition": {
        "fa": "این کار در وضعیت فعلی ممکن نیست",
        "en": "Not allowed in the current status",
    },
    "otp-invalid": {"fa": "کد تأیید درست نیست یا منقضی شده", "en": "Invalid or expired code"},
    "otp-rate-limited": {
        "fa": "تعداد درخواست کد زیاد است؛ کمی بعد دوباره امتحان کنید",
        "en": "Too many code requests",
    },
    "token-invalid": {"fa": "این لینک معتبر نیست یا منقضی شده", "en": "Invalid or expired link"},
    "resume-code-invalid": {
        "fa": "کد ادامه درست نیست یا منقضی شده",
        "en": "The continuation code is invalid or expired",
    },
    "section-closed": {
        "fa": "این بخش بسته شده و نمی‌توانید به آن برگردید",
        "en": "This section is closed",
    },
    "practice-only": {
        "fa": "این کار فقط در حالت تمرین ممکن است",
        "en": "Only available in practice mode",
    },
    "not-iranian-mobile": {
        "fa": "فعلاً فقط شماره‌ی موبایل ایران پذیرفته می‌شود",
        "en": "Only Iranian mobile numbers are accepted",
    },
    "mobile-verification-required": {
        "fa": "برای آزمون نشان، موبایل تأییدشده در حساب رسانا لازم است",
        "en": "A verified mobile number is required for badge exams",
    },
    "already-invited": {
        "fa": "این فرد قبلاً برای همین آزمون دعوت شده است",
        "en": "This person is already invited to this assessment",
    },
    "duplicate-attempt": {
        "fa": "این دعوت قبلاً استفاده شده است",
        "en": "An attempt already exists for this invitation",
    },
    "no-calculator": {
        "fa": "ماشین‌حساب برای این بخش مجاز نیست",
        "en": "The calculator is not allowed here",
    },
    "file-too-large": {"fa": "حجم فایل بیشتر از حد مجاز است", "en": "The file is too large"},
    "alt-text-required": {
        "fa": "برای تصویر سؤال یک توضیح بنویسید",
        "en": "Image questions need alt text",
    },
    "key-required": {"fa": "پاسخ درست سؤال را کامل نکرده‌اید", "en": "The answer key is incomplete"},
    "ai-unavailable": {"fa": "هوش مصنوعی فعلاً در دسترس نیست", "en": "AI is unavailable right now"},
    "export-limit": {
        "fa": "در این ساعت زیاد خروجی گرفته‌اید؛ یک ساعت دیگر امتحان کنید",
        "en": "Export limit reached",
    },
    "language-not-allowed": {
        "fa": "این زبان برای این سؤال مجاز نیست",
        "en": "This language is not allowed for this question",
    },
    "results-not-shared": {
        "fa": "متقاضی اجازه‌ی دیدن نتیجه را نداده یا پس گرفته است",
        "en": "The candidate did not share, or withdrew, the result",
    },
    "self-review-not-allowed": {
        "fa": "در این سازمان کسی نمی‌تواند سؤال خودش را بررسی کند",
        "en": "Self-review is not allowed in this organisation",
    },
    "human-action-required": {
        "fa": "این کار را فقط خود فرد می‌تواند انجام دهد",
        "en": "A person must do this",
    },
    "appeal-window-closed": {
        "fa": "مهلت درخواست بررسی دوباره گذشته است",
        "en": "The appeal window has passed",
    },
    "second-reviewer-required": {
        "fa": "اعتراض را باید ارزیاب دیگری بررسی کند",
        "en": "A different reviewer must decide the appeal",
    },
    "statement-window-closed": {
        "fa": "مهلت توضیح متقاضی گذشته است",
        "en": "The statement window has passed",
    },
    "unknown-language": {
        "fa": "این زبان برنامه‌نویسی پشتیبانی نمی‌شود",
        "en": "Unsupported programming language",
    },
    "no-sample-tests": {
        "fa": "این سؤال نمونه‌ی قابل اجرا ندارد",
        "en": "This question has no runnable samples",
    },
    "internal-only": {"fa": "این مسیر فقط برای سرویس‌های داخلی است", "en": "Internal services only"},
    "feature-off": {
        "fa": "این بخش اینجا روشن نیست",
        "en": "This feature is not enabled",
    },
}
register_titles(TITLES)


def not_found(what: str = "Not found") -> Problem:
    return Problem(404, "not-found", what)


def invalid_transition(current: str, target: str, **extra: Any) -> Problem:
    return Problem(
        409,
        "invalid-transition",
        "Not allowed in the current status",
        f"{current} → {target}",
        current=current,
        target=target,
        **extra,
    )


def human_required() -> Problem:
    return Problem(403, "human-action-required", "A person must do this", requires_human=True)
