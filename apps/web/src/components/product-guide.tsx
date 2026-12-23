import { ArrowLeft, Plus, BookOpen, Award, Users } from "lucide-react";
import { Link } from "@/i18n/navigation";

export function ProductGuide({ fa }: { fa: boolean }) {
  const steps = [
    {
      Icon: BookOpen,
      title: fa ? "برای یادگیری" : "For learning",
      description: fa
        ? "ابتدا در یک آزمون تمرینی شرکت کنید تا بدانید کدام موضوع‌ها را باید بیشتر مرور کنید."
        : "Take a practice test to see which topics deserve more attention.",
    },
    {
      Icon: Award,
      title: fa ? "برای ارائهٔ مهارت" : "For credentials",
      description: fa
        ? "پس از قبولی در آزمون نشان، لینک اعتبارسنجی را برای کارفرما بفرستید."
        : "When you pass a badge assessment, send its verification link to an employer.",
    },
    {
      Icon: Users,
      title: fa ? "برای استخدام" : "For employers",
      description: fa
        ? "از کتابخانهٔ آزمون‌ها ارزیابی متناسب با نقش بسازید و برای متقاضی دعوت‌نامه بفرستید."
        : "Build a role-specific assessment from the library and invite candidates.",
    },
  ];
  return (
    <section className="product-guide" aria-labelledby="guide-title">
      <div>
        <h2 id="guide-title">{fa ? "آزمون مناسب شما" : "Find the right assessment"}</h2>
        <p>
          {fa
            ? "با حساب رسانا نتیجه‌ها و نشان‌هایتان را یک‌جا نگه دارید. هر نشان، صفحهٔ اعتبارسنجی خودش را دارد."
            : "Keep results and badges together in your Resana account. Each badge has a public verification page."}
        </p>
        <Link href="/tests">
          {fa ? "آزمون‌های مهارت" : "Browse skill tests"}
          <ArrowLeft aria-hidden className="size-5 ltr:rotate-180" />
        </Link>
      </div>
      <div>
        {steps.map(({ Icon, title, description }, index) => (
          <details key={title} open={index === 0}>
            <summary>
              <Icon aria-hidden />
              {title}
              <Plus aria-hidden />
            </summary>
            <p>{description}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
