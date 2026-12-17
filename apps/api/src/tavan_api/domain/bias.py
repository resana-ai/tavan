"""A rule-based bias and quality lint of question text (spec §7: the fallback when no model answers,
and a floor under the model's own review). Returns findings; a person always decides."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    code: str
    message_fa: str
    message_en: str
    excerpt: str


# (code, regex over canonical text, message fa, message en)
RULES: list[tuple[str, str, str, str]] = [
    (
        "gendered_language",
        r"(?:^|\W)(?:مرد|خانم|آقا)(?:\W|$)",
        "زبان جنسیتی: متن را خنثی کنید.",
        "Gendered wording: make the text neutral.",
    ),
    (
        "gendered_language",
        r"(?:^|\W)(?:he|she|his|her|businessman|salesman)(?:\W|$)",
        "زبان جنسیتی.",
        "Gendered wording.",
    ),
    (
        "religion_politics",
        r"(?:مذهب|دین|سیاست|حزب|انتخابات|قومیت|ترک|کرد|لر|بلوچ)",
        "اشاره به مذهب، سیاست یا قومیت که به مهارت ربطی ندارد.",
        "Mentions religion, politics or ethnicity unrelated to the skill.",
    ),
    (
        "city_centric",
        r"(?:تهران|ونک|سعادت.?آباد|ولیعصر|تجریش)",
        "مثال تهران‌محور؛ مثال بی‌طرف از شهر بیاورید.",
        "Tehran-centric example; use a neutral setting.",
    ),
    (
        "cultural_knowledge",
        r"(?:سریال|فوتبال|پرسپولیس|استقلال|نوروز|محرم|رمضان|عید)",
        "دانش فرهنگی بی‌ربط به مهارت.",
        "Cultural knowledge unrelated to the skill.",
    ),
    (
        "person_name",
        r"(?:علی|محمد|فاطمه|زهرا|رضا|مریم|حسین|سارا)",
        "نام شخص در متن؛ نام‌ها می‌توانند سوگیری بسازند.",
        "A personal name can introduce bias.",
    ),
    (
        "negation",
        r"(?:کدام.*نیست|غلط است|درست نیست|which of the following is not)",
        "سؤال منفی گیج‌کننده است؛ مثبت بنویسید.",
        "Negative stem is confusing; ask it positively.",
    ),
    (
        "absolute",
        r"(?:همیشه|هرگز|هیچ‌گاه|always|never)",
        "کلمه‌ی مطلق در گزینه‌ها سرنخ پاسخ می‌دهد.",
        "An absolute word hints at the answer.",
    ),
    ("age", r"(?:جوان|پیر|سالمند|young|old person)", "اشاره به سن.", "Mentions age."),
]
_COMPILED = [(c, re.compile(p, re.IGNORECASE), fa, en) for c, p, fa, en in RULES]


def lint(
    text: str,
    *,
    alt_text_required: bool = False,
    has_image: bool = False,
    alt_text: str | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    body = text  # word boundaries matter to the regexes
    for code, pattern, fa, en in _COMPILED:
        match = pattern.search(body)
        if match:
            findings.append(Finding(code, fa, en, match.group(0).strip()[:40]))
    if (has_image or alt_text_required) and not (alt_text or "").strip():
        findings.append(
            Finding(
                "missing_alt_text",
                "برای تصویر توضیح بنویسید.",
                "Image alt text is required.",
                "",
            )
        )
    if len(text.strip()) < 10:
        findings.append(
            Finding(
                "too_short", "متن سؤال بسیار کوتاه است.", "The question text is very short.", ""
            )
        )
    return findings
