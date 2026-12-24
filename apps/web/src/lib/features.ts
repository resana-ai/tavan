import { BookOpen, Award, ClipboardCheck } from "lucide-react";

export function features(fa: boolean) {
  return [
    {
      href: "/tests",
      Icon: BookOpen,
      device: "terminal" as const,
      label: fa ? "آزمون‌های مهارتی" : "Skill tests",
      instructions: fa
        ? "فهرست را بر اساس سطح و زبان فیلتر کنید. زمان و قوانین هر آزمون را پیش از شروع بخوانید. برای آشنایی با ساختار، از حالت تمرین شروع کنید."
        : "Filter by level and language. Review the time limit and rules before starting. Use practice mode to become familiar with the format.",
    },
    {
      href: "/me/badges",
      Icon: Award,
      device: "certificate" as const,
      label: fa ? "نشان‌ها" : "Badges",
      instructions: fa
        ? "پس از موفقیت در آزمون نشان، نشان خود را باز کنید و لینک تأیید را کپی کنید. گیرنده می‌تواند وضعیت اعتبار آن را از صفحهٔ عمومی بررسی کند."
        : "After passing a badge assessment, open the badge and copy its verification link. Recipients can check its status on the public page.",
    },
    {
      href: "/org/assessments",
      Icon: ClipboardCheck,
      device: "approval" as const,
      label: fa ? "ارزیابی متقاضی" : "Candidate assessment",
      instructions: fa
        ? "با دسترسی استخدام، آزمون‌های مرتبط با نقش را در یک ارزیابی قرار دهید. مهلت پاسخ را تعیین و دعوت‌نامه بفرستید. پاسخ‌های نیازمند بازبینی را پیش از نتیجه‌گیری مرور کنید."
        : "Recruiters can group tests by role. Set a deadline and invite candidates. Review flagged responses before drawing a conclusion.",
    },
  ] as const;
}
