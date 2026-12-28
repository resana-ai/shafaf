# شفاف · رابط‌ها

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md) · [English](../en/interfaces.md)

هسته می‌تواند داده‌های در دسترس بازار را کنار بررسی پیشنهاد قرار دهد. متن قرارداد را جداگانه در سپر بخوانید و برای مقایسهٔ اعداد به شفاف برگردید.

<p align="center"><img src="../figures/connections.svg" alt="اتصال و تبادل رویداد" width="496"></p>

برای هر درخواست از نشانی سرویس همان محیط و توکن مختص مخاطب آن استفاده کنید. الگوی مسیر را با شناسهٔ پروندهٔ مجاز پر کنید. روش، پارامترها و پاسخ را در مرجع تعاملی بخوانید.

[مرجع تعاملی](../../../apps/web/public/reference/index.html) · [اتصال‌ها](../../explore.html?lang=fa#connections) · [فیلتر ابزارها](../../explore.html?lang=fa#tools)

## دامنه‌های دسترسی

خط تیره یعنی این ویژگی در شرح عمومی آن دامنه ثبت نشده است. مجوز مؤثر را در نشست جاری بررسی کنید.

| دامنه | کاربرد | دستیار | فقط کارکنان |
| --- | --- | --- | --- |
| `shafaf.salaries:read` | دیدن آمار حقوق | بله | — |
| `shafaf.contributions:read` | دیدن مشارکت‌ها و دسترسی خودت | بله | — |
| `shafaf.contributions:write` | ثبت، تأیید، ویرایش و حذف حقوق خودت | بله | — |
| `shafaf.companies:read` | خواندن شرکت‌ها، امتیازها، نظرها و تجربه‌های مصاحبه | بله | — |
| `shafaf.reviews:write` | نوشتن و مدیریت نظر، رأی و گزارش تخلف خودت | — | — |
| `shafaf.employer:read` | دیدن صف نظرها، آمار و تنظیمات صفحه‌ی شرکت | بله | — |
| `shafaf.employer:write` | مدیریت صفحه، پاسخ رسمی، اعضا و تنظیمات | بله | — |
| `shafaf.benchmarks:read` | دیدن و دانلود گزارش‌های حقوق بازار | — | — |
| `shafaf.benchmarks:write` | سفارش و به‌روزرسانی گزارش حقوق بازار | — | — |
| `shafaf.data:read` | آمار کلی برای شریک‌ها | — | — |
| `shafaf.moderation:write` | صف‌ها و تصمیم‌های بررسی محتوا | — | بله |
| `shafaf.reference:write` | تورم، نرخ ارز و برگشت به آمار قبلی | — | بله |

## ابزارهای MCP

<p align="center"><img src="../figures/tools.svg" alt="گردش کار و ابزارها" width="496"></p>

ردیف‌ها کلاس هر ابزار را نشان می‌دهند. برای هر تغییر ابتدا سیاست همان ابزار و مراحل تأیید را بخوانید.

| ابزار | نوع | نیاز به فعال‌سازی در مرجع |
| --- | --- | --- |
| `shafaf.claim_company` | `critical` | خیر |
| `shafaf.delete_all_my_contributions` | `critical` | خیر |
| `shafaf.delete_answer` | `critical` | خیر |
| `shafaf.delete_company_review` | `critical` | خیر |
| `shafaf.delete_interview_experience` | `critical` | خیر |
| `shafaf.delete_my_contribution` | `critical` | خیر |
| `shafaf.export_employer_statistics` | `critical` | خیر |
| `shafaf.export_my_data` | `critical` | خیر |
| `shafaf.order_benchmark_report` | `critical` | خیر |
| `shafaf.pay_benchmark_report` | `critical` | خیر |
| `shafaf.refresh_benchmark_report` | `critical` | خیر |
| `shafaf.remove_company_manager` | `critical` | خیر |
| `shafaf.set_company_manager` | `critical` | خیر |
| `shafaf.share_interview_experience` | `critical` | خیر |
| `shafaf.update_company_review` | `critical` | خیر |
| `shafaf.update_interview_experience` | `critical` | خیر |
| `shafaf.write_company_review` | `critical` | خیر |
| `shafaf.answer_review` | `outward` | خیر |
| `shafaf.appeal_moderation` | `outward` | خیر |
| `shafaf.report_content` | `outward` | خیر |
| `shafaf.report_wrong_summary` | `outward` | خیر |
| `shafaf.submit_salary` | `outward` | خیر |
| `shafaf.suggest_company` | `outward` | خیر |
| `shafaf.suggest_role` | `outward` | خیر |
| `shafaf.update_answer` | `outward` | خیر |
| `shafaf.update_company_page` | `outward` | خیر |
| `shafaf.update_my_salary_report` | `outward` | خیر |
| `shafaf.calculate_future_value` | `read` | خیر |
| `shafaf.calculate_net_salary` | `read` | خیر |
| `shafaf.calculate_real_value` | `read` | خیر |
| `shafaf.check_benchmark_coverage` | `read` | خیر |
| `shafaf.check_review_text` | `read` | خیر |
| `shafaf.check_salary_report` | `read` | خیر |
| `shafaf.compare_salaries` | `read` | خیر |
| `shafaf.convert_currency` | `read` | خیر |
| `shafaf.get_advertised_salary` | `read` | خیر |
| `shafaf.get_appeal` | `read` | خیر |
| `shafaf.get_benchmark_report` | `read` | خیر |
| `shafaf.get_company_claim` | `read` | خیر |
| `shafaf.get_company_insights` | `read` | خیر |
| `shafaf.get_company_ratings` | `read` | خیر |
| `shafaf.get_company_salaries` | `read` | خیر |
| `shafaf.get_company_summary` | `read` | خیر |
| `shafaf.get_employer_settings` | `read` | خیر |
| `shafaf.get_employer_statistics` | `read` | خیر |
| `shafaf.get_exchange_rate` | `read` | خیر |
| `shafaf.get_interview_experience` | `read` | خیر |
| `shafaf.get_interview_statistics` | `read` | خیر |
| `shafaf.get_my_access` | `read` | خیر |
| `shafaf.get_my_salary_report` | `read` | خیر |
| `shafaf.get_my_settings` | `read` | خیر |
| `shafaf.get_payroll_rules` | `read` | خیر |
| `shafaf.get_price_index` | `read` | خیر |
| `shafaf.get_remote_salary` | `read` | خیر |
| `shafaf.get_review` | `read` | خیر |
| `shafaf.get_salaries` | `read` | خیر |
| `shafaf.get_salary_benchmark` | `read` | خیر |
| `shafaf.get_salary_coverage` | `read` | خیر |
| `shafaf.get_salary_distribution` | `read` | خیر |
| `shafaf.get_salary_position` | `read` | خیر |
| `shafaf.get_salary_trend` | `read` | خیر |
| `shafaf.list_benchmark_reports` | `read` | خیر |
| `shafaf.list_company_managers` | `read` | خیر |
| `shafaf.list_company_reviews` | `read` | خیر |
| `shafaf.list_industries` | `read` | خیر |
| `shafaf.list_interview_experiences` | `read` | خیر |
| `shafaf.list_locations` | `read` | خیر |
| `shafaf.list_my_companies` | `read` | خیر |
| `shafaf.list_my_content_reports` | `read` | خیر |
| `shafaf.list_my_contributions` | `read` | خیر |
| `shafaf.list_reviews_to_answer` | `read` | خیر |
| `shafaf.search_companies` | `read` | خیر |
| `shafaf.search_records` | `read` | خیر |
| `shafaf.search_roles` | `read` | خیر |
| `shafaf.mark_interview_helpful` | `write` | خیر |
| `shafaf.mark_review_helpful` | `write` | خیر |
| `shafaf.open_first_job_access` | `write` | خیر |
| `shafaf.unmark_review_helpful` | `write` | خیر |
| `shafaf.update_employer_settings` | `write` | خیر |
| `shafaf.update_my_settings` | `write` | خیر |

## رویدادها

| مسیر | نام‌های ثبت‌شده |
| --- | --- |
| انتشار | `shafaf.salary.submitted`, `shafaf.review.published`, `shafaf.review.removed`, `shafaf.report.ready`, `shafaf.benchmark.updated` |
| مصرف | `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked`, `core.member.removed`, `core.org.closed`, `core.product.installed`, `core.product.uninstalled`, `core.entitlement.changed`, `core.invoice.paid`, `core.document.rendered`, `core.approval.decided`, `core.job.published`, `core.job.closed`, `kadr.job.published`, `kadr.job.closed`, `niroo.job.published` |
| وب‌هوک | `shafaf.review.published`, `shafaf.review.removed`, `shafaf.report.ready`, `shafaf.benchmark.updated` |

پیش از تکرار تحویل، شناسهٔ رویداد و وضعیت مقصد را با هم ببینید. مشخصات یک رویداد به معنای وجود اتصال فعال در محیط شما نیست.

## عملیات HTTP

| روش | مسیر | عنوان در قرارداد |
| --- | --- | --- |
| `POST` | `/v1/appeals` | File Appeal |
| `GET` | `/v1/appeals/{appeal_id}` | Get Appeal |
| `POST` | `/v1/calculator/future-value` | Future Value |
| `POST` | `/v1/calculator/fx` | Fx |
| `POST` | `/v1/calculator/net-gross` | Net Gross |
| `POST` | `/v1/calculator/real-value` | Real Value |
| `POST` | `/v1/captcha` | Captcha |
| `POST` | `/v1/captcha/solve` | Captcha Solve |
| `GET` | `/v1/companies` | List Companies |
| `GET` | `/v1/companies/{slug}` | Get Company |
| `GET` | `/v1/companies/{slug}/interviews` | List Interviews |
| `POST` | `/v1/companies/{slug}/interviews` | Create Interview |
| `GET` | `/v1/companies/{slug}/interviews/stats` | Interview Stats |
| `GET` | `/v1/companies/{slug}/ratings` | Ratings |
| `GET` | `/v1/companies/{slug}/reviews` | List Reviews |
| `POST` | `/v1/companies/{slug}/reviews` | Create Review |
| `GET` | `/v1/companies/{slug}/salaries` | Company Salaries |
| `GET` | `/v1/companies/{slug}/summary` | Summary |
| `POST` | `/v1/companies/{slug}/summary/report` | Report Summary Error |
| `POST` | `/v1/company-suggestions` | Suggest Company |
| `POST` | `/v1/content-reports` | Report Content |
| `GET` | `/v1/employer/benchmark-reports` | List Reports |
| `POST` | `/v1/employer/benchmark-reports` | Order Report |
| `POST` | `/v1/employer/benchmark-reports/coverage` | Report Coverage |
| `GET` | `/v1/employer/benchmark-reports/{report_id}` | Get Report |
| `POST` | `/v1/employer/benchmark-reports/{report_id}/checkout` | Pay Report |
| `GET` | `/v1/employer/benchmark-reports/{report_id}/download` | Download Report |
| `POST` | `/v1/employer/benchmark-reports/{report_id}/refresh` | Refresh Report |
| `POST` | `/v1/employer/claims` | Create Claim |
| `GET` | `/v1/employer/claims/{claim_id}` | Get Claim |
| `POST` | `/v1/employer/claims/{claim_id}/confirm` | Confirm Claim |
| `GET` | `/v1/employer/companies` | My Companies |
| `PATCH` | `/v1/employer/companies/{company_id}` | Patch Company |
| `GET` | `/v1/employer/companies/{company_id}/members` | Members |
| `DELETE` | `/v1/employer/companies/{company_id}/members/{user_id}` | Delete Member |
| `PUT` | `/v1/employer/companies/{company_id}/members/{user_id}` | Put Member |
| `POST` | `/v1/employer/companies/{company_id}/responses` | Post Response |
| `GET` | `/v1/employer/companies/{company_id}/reviews` | Review Queue |
| `GET` | `/v1/employer/companies/{company_id}/stats` | Company Stats |
| `GET` | `/v1/employer/companies/{company_id}/stats/export` | Stats Export |
| `DELETE` | `/v1/employer/responses/{response_id}` | Delete Response |
| `GET` | `/v1/employer/responses/{response_id}` | Read Response |
| `PATCH` | `/v1/employer/responses/{response_id}` | Patch Response |
| `GET` | `/v1/employer/settings` | Get Org Settings |
| `PATCH` | `/v1/employer/settings` | Patch Org Settings |
| `GET` | `/v1/industries` | Industries |
| `DELETE` | `/v1/interviews/{interview_id}` | Delete Interview |
| `GET` | `/v1/interviews/{interview_id}` | Get Interview |
| `PATCH` | `/v1/interviews/{interview_id}` | Edit Interview |
| `PUT` | `/v1/interviews/{interview_id}/vote` | Vote Interview |
| `GET` | `/v1/locations` | Locations |
| `GET` | `/v1/me/access` | My Access |
| `POST` | `/v1/me/access/first-job` | First Job |
| `GET` | `/v1/me/content-reports` | My Reports |
| `DELETE` | `/v1/me/contributions` | Delete All |
| `GET` | `/v1/me/contributions` | My Contributions |
| `DELETE` | `/v1/me/contributions/{contribution_id}` | Delete Contribution |
| `PATCH` | `/v1/me/contributions/{contribution_id}` | Edit Contribution |
| `GET` | `/v1/me/export` | Export |
| `GET` | `/v1/me/settings` | Get Settings |
| `PATCH` | `/v1/me/settings` | Patch Settings |
| `GET` | `/v1/methodology` | Methodology |
| `GET` | `/v1/moderation/cases` | List Cases |
| `GET` | `/v1/moderation/cases/{case_id}` | Get Case |
| `POST` | `/v1/moderation/cases/{case_id}/claim` | Claim Case |
| `POST` | `/v1/moderation/cases/{case_id}/decisions` | Decide Case |
| `GET` | `/v1/moderation/claims` | List Claims |
| `POST` | `/v1/moderation/claims/{claim_id}/decisions` | Decide Claim |
| `POST` | `/v1/moderation/companies/merge` | Merge Companies |
| `GET` | `/v1/moderation/company-suggestions` | List Suggestions |
| `POST` | `/v1/moderation/company-suggestions/{suggestion_id}/decisions` | Decide Suggestion |
| `GET` | `/v1/moderation/takedowns` | List Takedowns |
| `POST` | `/v1/moderation/takedowns/{takedown_id}/decisions` | Takedown Decision |
| `GET` | `/v1/ops/aggregates` | List Aggregate Versions |
| `POST` | `/v1/ops/aggregates/{version}/rollback` | Rollback |
| `POST` | `/v1/ops/contributor-links/{pseudonym}/access` | Link Access |
| `GET` | `/v1/ops/price-index` | List Price Index |
| `POST` | `/v1/ops/price-index` | Enter Price Index |
| `POST` | `/v1/ops/price-index/{month}/approve` | Approve Price Index |
| `GET` | `/v1/reference/fx-rates` | Fx Rates |
| `GET` | `/v1/reference/payroll-rules` | Payroll Rules |
| `GET` | `/v1/reference/price-index` | Price Index |
| `POST` | `/v1/reviews/preview` | Preview |
| `DELETE` | `/v1/reviews/{review_id}` | Delete Review |
| `GET` | `/v1/reviews/{review_id}` | Get Review |
| `PATCH` | `/v1/reviews/{review_id}` | Edit Review |
| `DELETE` | `/v1/reviews/{review_id}/vote` | Unvote Review |
| `PUT` | `/v1/reviews/{review_id}/vote` | Vote Review |
| `POST` | `/v1/role-suggestions` | Suggest Role |
| `GET` | `/v1/roles` | Search Roles |
| `GET` | `/v1/roles/{role_id}` | Get Role |
| `GET` | `/v1/salaries` | Statistics of one cell |
| `GET` | `/v1/salaries/advertised` | Advertised |
| `POST` | `/v1/salaries/compare` | Compare |
| `GET` | `/v1/salaries/coverage` | Coverage |
| `GET` | `/v1/salaries/distribution` | Distribution |
| `GET` | `/v1/salaries/position` | Position |
| `GET` | `/v1/salaries/remote` | Remote |
| `GET` | `/v1/salaries/trends` | Trends |
| `POST` | `/v1/salary-submissions` | Create Salary |
| `POST` | `/v1/salary-submissions/preflight` | Preflight |
| `GET` | `/v1/salary-submissions/{submission_id}` | Get Salary |
| `POST` | `/v1/salary-submissions/{submission_id}/verifications` | Start Verification |
| `POST` | `/v1/salary-submissions/{submission_id}/verifications/{verification_id}/confirm` | Confirm Verification |
| `POST` | `/v1/takedown-requests` | Create Takedown |
| `POST` | `/v1/takedown-requests/contact` | Takedown Contact |
| `GET` | `/v1/takedown-requests/{takedown_id}` | Get Takedown |
| `POST` | `/v1/takedown-requests/{takedown_id}/appeals` | Takedown Appeal |
| `POST` | `/v1/takedown-requests/{takedown_id}/author-responses` | Author Response |
| `GET` | `/v1/transparency` | Transparency |
| `GET` | `/v1/webhook-event-types` | Webhook Event Types |

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md)
