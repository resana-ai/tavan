# توان · امکانات

[معرفی](index.md) · **امکانات** · [دستیار و عامل‌ها](agents.md) · [رابط‌ها](interfaces.md) · [راه‌اندازی](deployment.md) · [English](../en/features.md)

از شرح شغل یک آزمون کوتاه بسازید. پرسش‌ها، زمان و شیوهٔ نمره‌دهی را از نگاه متقاضی ببینید. یک پاسخ را پیش از مقایسهٔ نتایج تا صف بررسی انسانی دنبال کنید.

<p align="center"><img src="../figures/features.svg" alt="آغاز کار و راهنماها" width="496"></p>

| راهنما | پیش از شروع |
| --- | --- |
| [مقایسهٔ طرح‌های ارزیابی](features.md#topic-compare-plans) | در سازمان، مسئول استخدام از ارزیابی‌ها به مقایسهٔ طرح‌ها می‌رود. |
| [از شرح شغل تا پیش‌نویس](features.md#topic-job-brief) | مسئول استخدام در ارزیابی‌ها ← مقایسهٔ طرح‌ها، بخش وارد کردن شرح شغل را باز می‌کند. |
| [پیش‌نمایش و انتشار](features.md#topic-publish-assessment) | مسئول استخدام یک پیش‌نویس را از فهرست ارزیابی‌ها باز می‌کند. |
| [دعوت کاندیدها](features.md#topic-invite-candidates) | مسئول استخدام در یک ارزیابی منتشرشده گزینهٔ دعوت را انتخاب می‌کند. |
| [مقایسهٔ نتایج](features.md#topic-compare-results) | اعضای مجاز به مشاهدهٔ نتایج، یک ارزیابی را باز می‌کنند و به نتایج می‌روند. |
| [بررسی پاسخ تشریحی](features.md#topic-review-queue) | بازبین مجاز در صف بررسی، نوع نمره‌دهی پاسخ تشریحی را انتخاب می‌کند. |
| [برنامهٔ تمرین بعدی](features.md#topic-practice-progress) | پس از ورود، از کتابخانهٔ آزمون‌ها یک آزمون انتخاب کنید. |
| [ادامهٔ آزمون](features.md#topic-resume-attempt) | کاندید از بخش آزمون‌های من، نوبت ناتمام را باز می‌کند. |
| [حریم خصوصی نشان](features.md#topic-badge-privacy) | پس از قبولی در آزمون نشان، بخش نشان‌های من را باز کنید. |
| [تعیین بازبین و طراح سؤال](features.md#topic-workspace-roles) | مدیر سازمان از تنظیمات به بخش اعضا و نقش‌های توان می‌رود. |
| [زمان و هزینهٔ دریافت نشان](features.md#topic-badge-study-plan) | یادگیرنده در فهرست عمومی آزمون‌ها، آزمون‌های موردنظرش را پیدا می‌کند. |

![توان](../../images/workspace.png)

توان ارزیابی، دعوت‌ها و پاسخ‌ها را کنار هم نگه می‌دارد. پیش از استفاده از امتیاز، پاسخ و یادداشت ارزیاب را ببینید. اجرای کد فعال‌سازی جداگانه می‌خواهد.

<a id="topic-compare-plans"></a>

## مقایسهٔ طرح‌های ارزیابی

<p align="center"><img src="../figures/guide-compare-plans.svg" alt="مقایسهٔ طرح‌های ارزیابی" width="496"></p>

در سازمان، مسئول استخدام از ارزیابی‌ها به مقایسهٔ طرح‌ها می‌رود.

### مراحل انجام

1. یک الگوی شغلی یا ارزیابی ذخیره‌شده را انتخاب کنید.
2. زمان را بین ۵ تا ۱۸۰ دقیقه و تعداد آزمون‌ها را بین ۱ تا ۱۰ تعیین کنید.
3. پس از مقایسه، پیشنهاد را اعمال کنید یا آزمون‌ها را خودتان انتخاب کنید.

### نمونهٔ عملی

رعنا الگوی تحلیلگر داده را با پیش‌نویس خودش مقایسه می‌کند. ۳۵ دقیقه و دو آزمون در نظر می‌گیرد و می‌بیند آیا SQL و استدلال هر دو پوشش دارند.

اگر استدلال جا افتاد، فقط زمان را به ۴۵ دقیقه برسانید و آزمون‌های پیشنهادی را دوباره مقایسه کنید. تا رسیدن به ترکیب مناسب، پیش‌نویس را دست‌نخورده نگه دارید.

### بررسی نتیجه

پیشنهاد با توجه به محدودیت‌ها مهارت‌های متفاوتی را پوشش می‌دهد. مهارت‌های باقی‌مانده، نیاز به اجرای کد و تعداد سؤال‌ها را بررسی کنید. بخش‌های سفارشی یا ناموجود قابل کپی نیستند.

> **نکتهٔ کاربردی**
>
> اگر مهارتی در برنامهٔ پیشنهادی نیست، ببینید زمان یا تعداد آزمون‌های مجاز برای آن کافی است یا نه. یکی از محدودیت‌ها را تغییر دهید و دوباره مقایسه کنید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/role-templates/{template_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Frole-templates%2F%7Btemplate_id%7D)
- [`GET /v1/assessments/{assessment_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fassessments%2F%7Bassessment_id%7D)
- [`tavan.get_role_template`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.get_role_template)
- [`tavan.get_assessment`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.get_assessment)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/compare-plans) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-job-brief"></a>

## از شرح شغل تا پیش‌نویس

<p align="center"><img src="../figures/guide-job-brief.svg" alt="از شرح شغل تا پیش‌نویس" width="496"></p>

مسئول استخدام در ارزیابی‌ها ← مقایسهٔ طرح‌ها، بخش وارد کردن شرح شغل را باز می‌کند.

### مراحل انجام

1. متنی بین ۲۰ تا ۲۰٬۰۰۰ کاراکتر بنویسید یا فایل متنی یا مارک‌داون را باز کنید.
2. اطلاعات شخصی را حذف کنید و پیشنهاد آزمون را بزنید.
3. آزمون‌ها و ترتیب آن‌ها را مرور کنید، نام جدیدی بدهید و پیش‌نویس را ذخیره کنید.

### نمونهٔ عملی

کار سرپرست پشتیبانی، اولویت‌بندی درخواست‌ها و نوشتن پاسخ‌های روشن است. پارسا این دو کار را در شرح موقعیت می‌آورد و تاریخچهٔ شرکت را کنار می‌گذارد.

برای هر آزمون پیشنهادی مشخص کنید کدام کار را می‌سنجد. اگر هیچ‌کدام به کدنویسی نیاز ندارد، آزمون برنامه‌نویسی را جایگزین کنید.

### بررسی نتیجه

متن فقط با درخواست شما به رسانا فرستاده می‌شود. بدون هوش مصنوعی هم پیشنهاد از روی کلمه‌ها کار می‌کند. ذخیرهٔ طرح دعوت‌نامه‌ای نمی‌فرستد. اگر نسخهٔ آزمونی عوض شده، صفحه را تازه کنید.

> **نکتهٔ کاربردی**
>
> اگر آزمون‌های نامرتبط پیشنهاد می‌شود، معرفی شرکت را حذف کنید و کارهای روزانه و مهارت‌های ضروری شغل را نگه دارید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/assessments/from-job`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2Ffrom-job)
- [`GET /v1/tests/{slug}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Ftests%2F%7Bslug%7D)
- [`tavan.suggest_assessment_from_job`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.suggest_assessment_from_job)
- [`tavan.get_test`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.get_test)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/job-brief) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-publish-assessment"></a>

## پیش‌نمایش و انتشار

<p align="center"><img src="../figures/guide-publish-assessment.svg" alt="پیش‌نمایش و انتشار" width="496"></p>

مسئول استخدام یک پیش‌نویس را از فهرست ارزیابی‌ها باز می‌کند.

### مراحل انجام

1. بخش‌ها را بررسی کنید، مهلت را به روز و فاصلهٔ یادآوری‌ها را به ساعت وارد کنید و تنظیمات را ذخیره کنید.
2. پیش از تأیید انتشار، آزمون را از دید کاندید ببینید.

### نمونهٔ عملی

مونا برای سرپرستان فروشگاه ارزیابی آماده می‌کند. پنج روز برای تکمیل آن مهلت می‌دهد و فاصلهٔ یادآوری را ۲۴ ساعت می‌گذارد.

راهنما و محدودیت زمانی را در پیش‌نمایش ببینید. پس از انتشار، ارزیابی را باز کنید و پیش از آماده‌کردن دعوت‌ها، مهلت پنج‌روزه را بررسی کنید.

### بررسی نتیجه

پس از انتشار، بخش‌ها و نسخهٔ سؤال‌ها ثابت می‌مانند. هنوز می‌توانید مهلت و یادآوری‌ها را تغییر دهید. برای تغییر محتوا نسخهٔ جدیدی بسازید.

> **نکتهٔ کاربردی**
>
> اگر یادآوری‌ها زودتر از انتظار می‌رسند، واحدها را در تنظیمات ببینید. مهلت به روز و فاصلهٔ یادآورها به ساعت است.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/assessments/{assessment_id}/preview-attempts`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fpreview-attempts)
- [`POST /v1/assessments/{assessment_id}/publish`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fpublish)
- [`GET /v1/assessments/{assessment_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fassessments%2F%7Bassessment_id%7D)
- [`tavan.publish_assessment`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=outward+tavan.publish_assessment)
- [`tavan.get_assessment`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.get_assessment)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/publish-assessment) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-invite-candidates"></a>

## دعوت کاندیدها

<p align="center"><img src="../figures/guide-invite-candidates.svg" alt="دعوت کاندیدها" width="496"></p>

مسئول استخدام در یک ارزیابی منتشرشده گزینهٔ دعوت را انتخاب می‌کند.

### مراحل انجام

1. روش ارسال یا فقط لینک را انتخاب کنید.
2. نام، ایمیل یا شمارهٔ همراه و اگر لازم بود کد سیستم استخدام هر نفر را در سطری جدا بنویسید.
3. پیش از تأیید، مهلت و پیام را بخوانید.

### نمونهٔ عملی

کاوه برای گروه ۶۵ نفره یک CSV با یک ردیف برای هر داوطلب و شناسهٔ جذب او آماده می‌کند. برای تحویل از مسیر خود تیم، «فقط لینک» را انتخاب می‌کند.

فهرست را با دعوت‌های فعال تطبیق دهید. اگر کسی قبلاً دعوت شده، دعوت او را نگه دارید و مهلتش را بررسی کنید.

### بررسی نتیجه

برای بیش از ۵۰ ردیف از فایل CSV استفاده کنید. هر کاندید در هر ارزیابی فقط یک دعوت فعال دارد. تحویل پیام به تنظیمات کانال بستگی دارد.

> **نکتهٔ کاربردی**
>
> اگر نام یک نفر دو بار در فهرست است، پیش از بارگذاری دوبارهٔ کل فهرست ببینید دعوت فعال دارد یا نه.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/assessments/{assessment_id}/invitation-imports`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Finvitation-imports)
- [`tavan.list_test_invitations`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.list_test_invitations)
- [`tavan.get_test_invitation`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.get_test_invitation)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/invite-candidates) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-compare-results"></a>

## مقایسهٔ نتایج

<p align="center"><img src="../figures/guide-compare-results.svg" alt="مقایسهٔ نتایج" width="496"></p>

اعضای مجاز به مشاهدهٔ نتایج، یک ارزیابی را باز می‌کنند و به نتایج می‌روند.

### مراحل انجام

1. فهرست را بر اساس نمره، زمان یا تازگی مرتب کنید.
2. دو تا پنج آزمون تکمیل‌شده را انتخاب کنید و بخش‌ها را کنار هم ببینید.
3. برای جزئیات، گزارش هر نفر را باز کنید.

### نمونهٔ عملی

دو طراح ارزیابی یکسانی را تمام کرده‌اند و نفر سوم هنوز مشغول پاسخ دادن است. رها دو نوبت کامل‌شده را برای مقایسه انتخاب می‌کند.

بررسی کنید هر دو نتیجه به یک ارزیابی تعلق دارند. پس از تکمیل نوبت سوم مقایسه را تکرار کنید و نتیجهٔ ناتمام را صفر نگیرید.

### بررسی نتیجه

بازهٔ نمره، نشانه‌های مربوط به سلامت آزمون و وضعیت موقت را با هم ببینید. تا پایان بررسی صبر کنید. تصمیم استخدام بر عهدهٔ انسان است.

> **نکتهٔ کاربردی**
>
> اگر نمی‌توانید داوطلبی را انتخاب کنید، وضعیت پایان آزمون او را ببینید. برای مقایسه دو تا پنج آزمون پایان‌یافته انتخاب کنید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/assessments/{assessment_id}/results`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fresults)
- [`POST /v1/assessments/{assessment_id}/comparisons`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fassessments%2F%7Bassessment_id%7D%2Fcomparisons)
- [`tavan.list_assessment_results`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.list_assessment_results)
- [`tavan.compare_test_results`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.compare_test_results)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/compare-results) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-review-queue"></a>

## بررسی پاسخ تشریحی

<p align="center"><img src="../figures/guide-review-queue.svg" alt="بررسی پاسخ تشریحی" width="496"></p>

بازبین مجاز در صف بررسی، نوع نمره‌دهی پاسخ تشریحی را انتخاب می‌کند.

### مراحل انجام

1. یک مورد آزاد را به خود اختصاص دهید.
2. پاسخ را با معیارها بسنجید، نمرهٔ خود را وارد کنید و برای هر اصلاح دلیل بنویسید.
3. سپس نمره را ذخیره کنید.

### نمونهٔ عملی

امید تصحیح پاسخ تشریحی استدلال را بر عهده می‌گیرد اما متوجه می‌شود امروز فرصت اتمام آن را ندارد. کار را آزاد می‌کند تا همکار دیگری آن را بردارد.

کار آزادشده باید بدون نمره‌ای از طرف امید در صف تصحیح در دسترس باشد. همکارش می‌تواند پیش از نمره‌دهی آن را به عهده بگیرد.

### بررسی نتیجه

پیشنهاد هوش مصنوعی به تأیید بازبین نیاز دارد. اگر همکار دیگری باید رسیدگی کند، مورد را آزاد کنید.

> **نکتهٔ کاربردی**
>
> اگر بازبین دیگر نمی‌تواند پاسخی را که شما برعهده گرفته‌اید انتخاب کند، کار را آزاد کنید تا به صف بازگردد.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/review-tasks`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Freview-tasks)
- [`POST /v1/review-tasks/{task_id}/claim`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Freview-tasks%2F%7Btask_id%7D%2Fclaim)
- [`POST /v1/review-tasks/{task_id}/release`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Freview-tasks%2F%7Btask_id%7D%2Frelease)
- [`tavan.take_grading_task`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=write+tavan.take_grading_task)
- [`tavan.return_grading_task`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=write+tavan.return_grading_task)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/review-queue) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-practice-progress"></a>

## برنامهٔ تمرین بعدی

<p align="center"><img src="../figures/guide-practice-progress.svg" alt="برنامهٔ تمرین بعدی" width="496"></p>

پس از ورود، از کتابخانهٔ آزمون‌ها یک آزمون انتخاب کنید.

### مراحل انجام

1. بخش‌ها، ابزارهای مجاز و موارد ثبت‌شده را بخوانید.
2. اگر سهمیه دارید تمرین را شروع کنید.
3. پس از چند نوبت، به بخش پیشرفت من برگردید.

### نمونهٔ عملی

لاله به فاصلهٔ یک هفته دو بار تمرین می‌کند و برای مقایسهٔ عملکردش در همان مهارت سابقه را باز می‌کند.

هر دو نوبت باید تمرینی باشند. پیش از پیگیری نشان تازه، ببینید لاله آزمون جداگانهٔ دریافت نشان را گذرانده است یا نه.

### بررسی نتیجه

تمرین روی نشان شما اثری ندارد. روند شخصی و نقاط ضعف سه نوبت اخیر کمک می‌کنند تمرین بعدی را انتخاب کنید.

> **نکتهٔ کاربردی**
>
> اگر نمرهٔ بالای تمرین نشان شما را تغییر نداده، ببینید آزمون نشان داده‌اید یا تمرین کرده‌اید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/practice-attempts`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fpractice-attempts)
- [`GET /v1/me/attempts`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fme%2Fattempts)
- [`GET /v1/me/badges`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fme%2Fbadges)
- [`tavan.list_my_attempts`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.list_my_attempts)
- [`tavan.get_my_progress`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.get_my_progress)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/practice-progress) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-resume-attempt"></a>

## ادامهٔ آزمون

<p align="center"><img src="../figures/guide-resume-attempt.svg" alt="ادامهٔ آزمون" width="496"></p>

کاندید از بخش آزمون‌های من، نوبت ناتمام را باز می‌کند.

### مراحل انجام

1. وضعیت آزمون را ببینید.
2. روی دستگاهی که می‌خواهید با آن ادامه دهید، گزینهٔ ادامه در محیط آزمون را بزنید.

### نمونهٔ عملی

امین پس از پرسش هشتم باید از لپ‌تاپ به رایانهٔ رومیزی برود. صبر می‌کند پاسخ‌ها همگام شوند و سپس شناسهٔ نوبت و کد انتقال را در رایانهٔ دوم وارد می‌کند.

کار را روی دستگاه دوم ادامه دهید. پیش از رفتن به پرسش بعدی، پاسخ‌های ذخیره‌شده تا پرسش هشتم و زمان باقی‌مانده را بررسی کنید.

### بررسی نتیجه

با ادامهٔ آزمون، دسترسی دستگاه قبلی بسته می‌شود و پاسخ‌های ذخیره‌شده باقی می‌مانند. نمرهٔ موقت ممکن است در بررسی تغییر کند.

> **نکتهٔ کاربردی**
>
> اگر پس از تعویض دستگاه دسترسی دستگاه اول بسته شد، روی دستگاه تازه ادامه دهید و پاسخ‌های ذخیره‌شده را بررسی کنید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/attempts/{attempt_id}/resume-codes`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fattempts%2F%7Battempt_id%7D%2Fresume-codes)
- [`POST /v1/attempts/resume`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=post+%2Fv1%2Fattempts%2Fresume)
- [`GET /v1/attempts/{attempt_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fattempts%2F%7Battempt_id%7D)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/resume-attempt) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-badge-privacy"></a>

## حریم خصوصی نشان

<p align="center"><img src="../figures/guide-badge-privacy.svg" alt="حریم خصوصی نشان" width="496"></p>

پس از قبولی در آزمون نشان، بخش نشان‌های من را باز کنید.

### مراحل انجام

1. برای نشان، نمایش عمومی، فقط با لینک یا خصوصی را انتخاب کنید.
2. لینک تأیید یا کد QR را فقط به گیرندهٔ موردنظر بدهید.

### نمونهٔ عملی

تینا می‌خواهد نشان مهارتش را بدون نمایش عمومی به یک مسئول جذب نشان بدهد. تفاوت «خصوصی» و «فقط با لینک» را بررسی می‌کند.

هر کس لینک را داشته باشد می‌تواند نشان «فقط با لینک» را ببیند. اگر این دامنه برای تینا پذیرفتنی نیست، نشان را خصوصی نگه دارید. در غیر این صورت پیش از ارسال، صفحهٔ اشتراک را بررسی کنید.

### بررسی نتیجه

حالت خصوصی صفحهٔ تأیید را می‌بندد. اگر گیرنده به صفحه دسترسی ندارد، پیش از ارسال دوباره وضعیت نشان و تنظیمات نمایش آن را بررسی کنید.

> **نکتهٔ کاربردی**
>
> اگر گیرنده نمی‌تواند نشان خصوصی را ببیند، گزینهٔ «فقط با پیوند» را بررسی کنید. هر دارندهٔ پیوند می‌تواند صفحهٔ تأیید را ببیند.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/me/badges`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fme%2Fbadges)
- [`PATCH /v1/me/badges/{badge_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=patch+%2Fv1%2Fme%2Fbadges%2F%7Bbadge_id%7D)
- [`GET /v1/badges/{badge_id}/page`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Fbadges%2F%7Bbadge_id%7D%2Fpage)
- [`tavan.list_my_badges`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.list_my_badges)
- [`tavan.update_my_badge`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=critical+tavan.update_my_badge)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/badge-privacy) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-workspace-roles"></a>

## تعیین بازبین و طراح سؤال

<p align="center"><img src="../figures/guide-workspace-roles.svg" alt="تعیین بازبین و طراح سؤال" width="496"></p>

مدیر سازمان از تنظیمات به بخش اعضا و نقش‌های توان می‌رود.

### مراحل انجام

1. عضو را پیدا کنید و نقش او را در رسانا ببینید.
2. بر اساس مسئولیتش دسترسی طراح سؤال یا بازبین بدهید.
3. وقتی نیازی به دسترسی نبود آن را بردارید.

### نمونهٔ عملی

مدیر فضای کاری پشتیبانی، مریم را برای یک هفته تصحیح پاسخ‌های تشریحی به تیم می‌آورد. مریم برای این کار نقش بازبین را لازم دارد.

بررسی کنید در فضای کاری درست، نقش بازبین در ردیف مریم آمده باشد. پس از هفتهٔ تصحیح، همین نقش را بدون تغییر نقش سازمانی او بردارید.

### بررسی نتیجه

این دو نقش در توان مدیریت می‌شوند. تغییر نقش‌های سراسری سازمان در رسانا انجام می‌شود.

> **نکتهٔ کاربردی**
>
> اگر طراح سؤال به صف بررسی دسترسی ندارد، نقش توان او را در فضای کاری درست ببینید. نقش طراح و بازبین جداگانه تعیین می‌شوند.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/org/member-roles`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Forg%2Fmember-roles)
- [`DELETE /v1/org/member-roles/{user_id}/{role}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=delete+%2Fv1%2Forg%2Fmember-roles%2F%7Buser_id%7D%2F%7Brole%7D)
- [`tavan.list_member_roles`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.list_member_roles)
- [`tavan.remove_member_role`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=critical+tavan.remove_member_role)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/workspace-roles) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-badge-study-plan"></a>

## زمان و هزینهٔ دریافت نشان

<p align="center"><img src="../figures/guide-badge-study-plan.svg" alt="زمان و هزینهٔ دریافت نشان" width="496"></p>

یادگیرنده در فهرست عمومی آزمون‌ها، آزمون‌های موردنظرش را پیدا می‌کند.

### مراحل انجام

1. از نتایج همین صفحه آزمون اضافه کنید و زمان روزانه را انتخاب کنید.
2. مجموع زمان، تعداد سؤال‌ها و هزینهٔ نشان‌ها را مقایسه کنید.
3. اگر یک نوبت طولانی است، آزمونی را حذف کنید یا زمان بیشتری بگذارید.

### نمونهٔ عملی

حمید روزی ۳۰ دقیقه فرصت دارد و آزمون‌هایی با زمان‌های ۱۵، ۲۵ و ۴۰ دقیقه برمی‌گزیند. پیش از انتخاب آزمون نشان، برنامه را می‌بیند.

آزمون ۴۰ دقیقه‌ای در یک نوبت جا نمی‌شود. روزی با فرصت بیشتر در نظر بگیرید یا این آزمون را بردارید و برنامهٔ تازه را بگیرید. با برنامه‌ریزی خریدی انجام نمی‌شود.

### بررسی نتیجه

پیش از تغییر فیلترها برنامه را دریافت کنید. این برآورد آزمونی را رزرو نمی‌کند و مبلغی از شما نمی‌گیرد.

> **نکتهٔ کاربردی**
>
> اگر برنامهٔ روزانه طولانی است، ببینید آیا یک آزمون به‌تنهایی از زمانتان بیشتر است. آن را حذف کنید یا وقت بیشتری در نظر بگیرید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/tests/{slug}`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=api&item=get+%2Fv1%2Ftests%2F%7Bslug%7D)
- [`tavan.get_test`](../../../apps/web/public/reference/index.html?lang=fa&product=tavan&section=tools&item=read+tavan.get_test)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/badge-study-plan) · [همهٔ قابلیت‌ها](features.md)

[معرفی](index.md) · **امکانات** · [دستیار و عامل‌ها](agents.md) · [رابط‌ها](interfaces.md) · [راه‌اندازی](deployment.md)
