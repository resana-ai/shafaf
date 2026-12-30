"""Shafaf's RFC 9457 problem types (spec §6 "error codes") with fa/en titles.

``type`` is ``https://shafaf.resana.ai/problems/<slug>``; ``code`` is the slug with underscores.
"""

from typing import Any

from shafaf_api.errors import Problem
from shafaf_api.i18n import register_titles

TITLES: dict[str, dict[str, str]] = {
    "contribution-required": {
        "fa": "برای دیدن آمار کامل، یک تجربه‌ی معتبر ثبت کنید",
        "en": "A valid contribution is needed for the full data",
    },
    "daily-quota-exceeded": {
        "fa": "بازدیدهای امروزتان تمام شد؛ فردا دوباره سر بزنید",
        "en": "Today's quota of cell views is used up",
    },
    "captcha-required": {
        "fa": "برای ادامه نشان دهید ربات نیستید",
        "en": "Human check required",
    },
    "cell-below-threshold": {
        "fa": "هنوز گزارش کافی برای این انتخاب نداریم",
        "en": "No publishable data for this cell",
    },
    "unit-confirmation-required": {
        "fa": "واحد مبلغ نامشخص است",
        "en": "The unit of the amount is unclear",
    },
    "contribution-limit-reached": {
        "fa": "به سقف مشارکت رسیده‌اید",
        "en": "Contribution limit reached",
    },
    "edit-window-closed": {"fa": "مهلت ویرایش گذشته است", "en": "The edit window has closed"},
    "public-email-domain": {
        "fa": "ایمیل سازمانی با دامنه‌ی این شرکت لازم است",
        "en": "A work email on the company's domain is required",
    },
    "verification-failed": {"fa": "تأیید انجام نشد", "en": "Verification failed"},
    "verification-attempts-exceeded": {
        "fa": "تعداد تلاش‌های تأیید بیش از حد است",
        "en": "Too many verification attempts",
    },
    "self-review-forbidden": {
        "fa": "نماینده‌ی یک شرکت برای شرکت خودش نظر یا رأی نمی‌دهد",
        "en": "Employer representatives cannot review or vote for their own company",
    },
    "company-not-managed": {
        "fa": "سازمان شما مدیر این صفحه‌ی شرکت نیست",
        "en": "Your organisation does not manage this company page",
    },
    "response-exists": {
        "fa": "برای این نظر پاسخ رسمی ثبت شده است",
        "en": "An official reply already exists",
    },
    "duplicate-report": {
        "fa": "این محتوا را قبلاً گزارش کرده‌اید",
        "en": "You already reported this",
    },
    "coverage-insufficient": {
        "fa": "برای هیچ‌کدام از انتخاب‌هایتان هنوز گزارش کافی نداریم",
        "en": "No cell of this selection has publishable data",
    },
    "report-not-ready": {"fa": "گزارش هنوز آماده نیست", "en": "The report is not ready"},
    "role-not-found": {"fa": "نقش پیدا نشد", "en": "Role not found"},
    "company-not-found": {"fa": "شرکت پیدا نشد", "en": "Company not found"},
    "summary-not-found": {
        "fa": "خلاصه‌ی عمومی این شرکت در دسترس نیست",
        "en": "No public summary for this company",
    },
    "ruleset-unavailable": {
        "fa": "جدول مالیات و بیمه‌ی این سال هنوز نیامده است",
        "en": "No payroll ruleset for this year",
    },
    "index-unavailable": {
        "fa": "تورم این ماه هنوز ثبت نشده است",
        "en": "No price index for this month",
    },
    "rate-unavailable": {
        "fa": "نرخ ارز این تاریخ در دسترس نیست",
        "en": "No exchange rate for this date",
    },
    "invalid-transition": {
        "fa": "این کار در وضعیت فعلی ممکن نیست",
        "en": "Not allowed in the current status",
    },
    "two-person-rule": {
        "fa": "این کار تأیید نفر دوم را لازم دارد",
        "en": "A second person must approve",
    },
    "appeal-window-closed": {"fa": "مهلت اعتراض گذشته است", "en": "The appeal window has closed"},
    "appeal-exists": {
        "fa": "برای این تصمیم قبلاً اعتراض ثبت شده است",
        "en": "An appeal already exists",
    },
    "human-action-required": {
        "fa": "این کار را فقط خود شما می‌توانید انجام دهید",
        "en": "A person must do this",
    },
    "not-on-behalf-of": {
        "fa": "این کار را فقط خود شما می‌توانید انجام دهید",
        "en": "Only the user's own token may do this",
    },
    "company-pending": {
        "fa": "شرکت هنوز بررسی نشده است",
        "en": "The company is waiting for a moderator",
    },
    "pii-blocked": {
        "fa": "متن داده‌ی شخصی دارد؛ پیش‌نمایش را ببینید و اصلاح کنید",
        "en": "The text contains personal data",
    },
    "claim-exists": {
        "fa": "یک درخواست باز برای مالکیت این صفحه هست",
        "en": "A claim already exists",
    },
    "member-not-in-org": {
        "fa": "کاربر عضو سازمان شما نیست",
        "en": "The user is not a member of your organisation",
    },
    "plan-required": {"fa": "این قابلیت در پلن شما نیست", "en": "Not included in your plan"},
    "ai-unavailable": {"fa": "سرویس هوش مصنوعی در دسترس نیست", "en": "AI is unavailable"},
    "wrong-state": {"fa": "در این وضعیت ممکن نیست", "en": "Not possible in this state"},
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
