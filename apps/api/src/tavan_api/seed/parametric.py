"""Parametric questions (spec §3, §10): the numbers differ per attempt, so a leaked answer points to
one variant and a candidate cannot memorise the key. ``formula`` is evaluated with the same safe
evaluator for the key as for the feedback (``tavan_common.selection.evaluate``)."""

from typing import Any

# (skill, difficulty, body with {{vars}}, params, key)
PARAMETRIC: list[tuple[str, str, str, dict[str, Any], dict[str, Any]]] = [
    (
        "accounting.general",
        "medium",
        "شرکتی کالا به مبلغ {{p}} ریال می‌فروشد و مالیات بر ارزش افزوده‌ی ۱۰٪ به آن اضافه می‌شود. مبلغ کل فاکتور چند ریال است؟",
        {"vars": {"p": {"min": 1_000_000, "max": 9_000_000, "step": 100_000}}},
        {"formula": "p * 1.1", "tolerance": 1},
    ),
    (
        "accounting.general",
        "hard",
        "دارایی‌ای به بهای {{c}} ریال و ارزش اسقاط {{s}} ریال و عمر مفید ۵ سال خریداری شده است. استهلاک سالانه به روش خط مستقیم چند ریال است؟",
        {
            "vars": {
                "c": {"min": 100_000_000, "max": 500_000_000, "step": 10_000_000},
                "s": {"min": 0, "max": 20_000_000, "step": 5_000_000},
            }
        },
        {"formula": "(c - s) / 5", "tolerance": 1},
    ),
    (
        "payroll.insurance",
        "medium",
        "حقوق مشمول بیمه‌ی کارمندی {{w}} ریال است. سهم ۷ درصدی بیمه‌شده چند ریال است؟",
        {"vars": {"w": {"min": 8_000_000, "max": 30_000_000, "step": 500_000}}},
        {"formula": "w * 0.07", "tolerance": 1},
    ),
    (
        "payroll.insurance",
        "hard",
        "حقوق ساعتی یک کارمند {{h}} ریال است و {{n}} ساعت اضافه‌کار (با ضریب ۱٫۴) انجام داده است. مبلغ اضافه‌کار چند ریال است؟",
        {
            "vars": {
                "h": {"min": 40_000, "max": 120_000, "step": 5_000},
                "n": {"min": 4, "max": 30, "step": 2},
            }
        },
        {"formula": "h * n * 1.4", "tolerance": 1},
    ),
    (
        "excel.formulas",
        "easy",
        "در یک جدول، خانه‌ی A1 برابر {{a}} و B1 برابر {{b}} است. نتیجه‌ی فرمول `=A1*B1+A1` چیست؟",
        {"vars": {"a": {"min": 2, "max": 20, "step": 1}, "b": {"min": 2, "max": 20, "step": 1}}},
        {"formula": "a * b + a", "tolerance": 0},
    ),
    (
        "marketing.digital",
        "medium",
        "کمپینی {{imp}} نمایش و {{clk}} کلیک داشته است. نرخ کلیک (CTR) چند درصد است؟ (عدد را با دو رقم اعشار بنویسید)",
        {
            "vars": {
                "imp": {"choices": [10_000, 20_000, 50_000, 100_000]},
                "clk": {"min": 100, "max": 900, "step": 50},
            }
        },
        {"formula": "clk / imp * 100", "tolerance": 0.01},
    ),
    (
        "marketing.digital",
        "hard",
        "هزینه‌ی کمپین {{spend}} ریال بوده و {{n}} مشتری جدید جذب شده است. هزینه‌ی جذب هر مشتری (CAC) چند ریال است؟",
        {
            "vars": {
                "spend": {"min": 10_000_000, "max": 90_000_000, "step": 5_000_000},
                "n": {"choices": [10, 20, 25, 40, 50]},
            }
        },
        {"formula": "spend / n", "tolerance": 1},
    ),
]

# short-answer questions whose accepted spellings exercise the Persian normalisation
SHORT: list[tuple[str, str, str, list[str], str]] = [
    (
        "persian.writing",
        "easy",
        "واژه‌ی «می‌خواهم» را (با نیم‌فاصله) بنویسید.",
        ["می‌خواهم", "میخواهم", "می خواهم"],
        "پیشوند «می» با نیم‌فاصله جدا می‌شود.",
    ),
    (
        "accounting.general",
        "medium",
        "حساب «سود و زیان انباشته» در ترازنامه جزو کدام گروه است؟ (یک کلمه: دارایی، بدهی یا حقوق صاحبان سرمایه)",
        ["حقوق صاحبان سرمایه", "حقوق صاحبان سهام", "سرمایه"],
        "سود انباشته بخشی از حقوق صاحبان سرمایه است.",
    ),
    (
        "python.core",
        "easy",
        "کدام تابع داخلی پایتون طول یک لیست را برمی‌گرداند؟ (فقط نام تابع)",
        ["len", "len()"],
        "تابع داخلی len.",
    ),
    (
        "git.core",
        "easy",
        "دستور ساخت شاخه‌ی تازه و رفتن به آن در گیت (با switch) چیست؟",
        ["git switch -c", "git checkout -b"],
        "هر دو دستور شاخه می‌سازند و به آن می‌روند.",
    ),
]
