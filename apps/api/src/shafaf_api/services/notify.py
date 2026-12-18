"""Notifications (``comms``): what the author, the buyer or an employer is told, in Persian and English.

Messages carry a link and a policy code at most: never a figure, never the text of a review, never
the name of a requester. Delivery is best effort and never blocks the action that caused it.
"""

from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.services.contributors import Contributors
from shafaf_api.settings import Settings

log = structlog.get_logger()

CATALOG: dict[str, tuple[tuple[str, str], tuple[str, str]]] = {
    "shafaf.content.scheduled": (
        ("نوشته‌ی شما تأیید شد", "Your text was approved"),
        ("پس از چند روز منتشر می‌شود.", "It will be published in a few days."),
    ),
    "shafaf.content.published": (
        ("نوشته‌ی شما منتشر شد", "Your text was published"),
        ("می‌توانید آن را ببینید.", "You can see it now."),
    ),
    "shafaf.content.needs_changes": (
        ("نوشته‌ی شما نیاز به اصلاح دارد", "Your text needs a change"),
        (
            "دلیل را ببینید؛ می‌توانید متن را اصلاح یا اعتراض کنید.",
            "See the policy code; you can edit or appeal.",
        ),
    ),
    "shafaf.content.reject": (
        ("نوشته‌ی شما منتشر نمی‌شود", "Your text will not be published"),
        (
            "دلیل را ببینید؛ تا ۳۰ روز می‌توانید اعتراض کنید.",
            "See the policy code; you can appeal for 30 days.",
        ),
    ),
    "shafaf.content.remove": (
        ("نوشته‌ی منتشرشده‌ی شما برداشته شد", "Your published text was removed"),
        (
            "دلیل را ببینید؛ تا ۳۰ روز می‌توانید اعتراض کنید.",
            "See the policy code; you can appeal for 30 days.",
        ),
    ),
    "shafaf.content.publish_masked": (
        ("بخشی از نوشته‌ی شما پوشانده شد", "Part of your text was masked"),
        (
            "فقط اطلاعات شخصی را پوشانده‌ایم و معنای متن عوض نشده است.",
            "Only personal data was masked; the meaning is unchanged.",
        ),
    ),
    "shafaf.takedown.author_notice": (
        ("درخواست حذف قانونی درباره‌ی نوشته‌ی شما", "A legal takedown request about your text"),
        (
            "تا ۷ روز می‌توانید توضیح بدهید یا متن را ویرایش کنید.",
            "You have 7 days to explain or edit.",
        ),
    ),
    "shafaf.takedown.decided": (
        ("تصمیم درباره‌ی درخواست حذف قانونی", "Decision on the legal takedown request"),
        ("نتیجه و دلیل آن را ببینید.", "See the decision and its reason code."),
    ),
    "shafaf.employer.response": (
        ("کارفرما به نوشته‌ی شما پاسخ داد", "The employer replied to your text"),
        ("پاسخ رسمی را ببینید.", "See the official reply."),
    ),
    "shafaf.salary.accepted": (
        ("حقوق ثبت‌شده‌ی شما پذیرفته شد", "Your salary report was accepted"),
        ("", ""),
    ),
    "shafaf.salary.needs_review": (
        ("حقوق ثبت‌شده‌ی شما در انتظار بررسی است", "Your salary report is under review"),
        ("", ""),
    ),
    "shafaf.salary.rejected": (
        ("حقوق ثبت‌شده‌ی شما پذیرفته نشد", "Your salary report was not accepted"),
        (
            "این مبلغ با بقیه‌ی گزارش‌ها خیلی فرق دارد؛ دسترسی کامل باز نشد.",
            "It did not fit the data pattern; full access was withdrawn.",
        ),
    ),
    "shafaf.access.expiring": (
        ("دسترسی کامل شما ۳۰ روز دیگر تمام می‌شود", "Your full access ends in 30 days"),
        ("برای ادامه، حقوق خود را به‌روز کنید.", "Update your pay to keep it."),
    ),
    "shafaf.report.ready": (
        ("گزارش حقوق بازار آماده است", "Your market pay report is ready"),
        ("لینک گزارش را ببینید.", "Open the report."),
    ),
    "shafaf.report.failed": (
        ("گزارش حقوق بازار ساخته نشد", "The market pay report could not be built"),
        ("به پشتیبانی خبر داده‌ایم.", "Support was notified."),
    ),
    "shafaf.claim.result": (("نتیجه‌ی درخواست مدیریت صفحه", "Result of your page claim"), ("", "")),
    "shafaf.review.new": (
        ("نظر تازه‌ای روی صفحه‌ی شرکت شما منتشر شد", "A new review on your company page"),
        ("هیچ نشانه‌ای از نویسنده در آن نیست.", "Nothing about the author."),
    ),
}


def message(kind: str, reason: str | None = None) -> tuple[dict[str, str], dict[str, str]]:
    (title_fa, title_en), (body_fa, body_en) = CATALOG.get(
        kind, (("پیام شفاف", "Shafaf notice"), ("", ""))
    )
    suffix_fa, suffix_en = (f" (کد: {reason})", f" (code: {reason})") if reason else ("", "")
    return {"fa": title_fa, "en": title_en}, {"fa": body_fa + suffix_fa, "en": body_en + suffix_en}


async def deliver(
    session: AsyncSession, platform: Platform, contributors: Contributors, settings: Settings
) -> int:
    """Send what handlers queued on the session (``session.info['notify']``)."""
    queued: list[dict[str, Any]] = session.info.pop("notify", [])
    sent = 0
    for item in queued:
        title, body = message(item["kind"], item.get("reason"))
        link = f"{str(settings.public_url).rstrip('/')}/me/contributions"
        if await contributors.notify_author(
            session,
            platform,
            item["pseudonym"],
            kind=item["kind"],
            title=title,
            body=body,
            link=link,
        ):
            sent += 1
    return sent


async def to_users(
    platform: Platform,
    settings: Settings,
    user_ids: list[str],
    kind: str,
    *,
    path: str,
    org_id: str | None = None,
) -> None:
    """A notification to known users (a buyer, an employer's members): the link is all it carries."""
    if not user_ids:
        return
    title, body = message(kind)
    try:
        await platform.notify(
            user_ids=user_ids,
            kind=kind,
            title=title,
            body=body,
            link=f"{str(settings.public_url).rstrip('/')}{path}",
            org_id=org_id,
        )
    except CoreUnavailable, CoreError:
        log.warning("notification_failed", kind=kind)
