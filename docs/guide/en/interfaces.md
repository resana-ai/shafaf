# Shafaf · Interfaces

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md) · [فارسی](../fa/interfaces.md)

Core can combine the available market facts with offer checks. Review contractual wording separately in Separ and return to Shafaf for the underlying comparison.

<p align="center"><img src="../figures/connections.svg" alt="Service handoff and event delivery" width="496"></p>

Use the service base URL and audience-bound token for the target environment. Substitute identifiers from an authorized record. Inspect parameters, request fields and response types in the interactive reference before sending a request.

[Interactive reference](../../../apps/web/public/reference/index.html) · [Connections](../../explore.html?lang=en#connections) · [Filter tools](../../explore.html?lang=en#tools)

## Declared scopes

A dash means the public entry does not assert that flag. Verify effective permissions for the current session.

| Scope | Purpose | Assistant | Staff only |
| --- | --- | --- | --- |
| `shafaf.salaries:read` | Read salary statistics (depth follows give-to-get) | Yes | — |
| `shafaf.contributions:read` | See your own contributions and access | Yes | — |
| `shafaf.contributions:write` | Submit, verify, edit and delete your own salary | Yes | — |
| `shafaf.companies:read` | Read companies, ratings, reviews and interviews | Yes | — |
| `shafaf.reviews:write` | Write and manage your reviews, votes and reports | — | — |
| `shafaf.employer:read` | See the review queue, statistics and settings of a managed company page | Yes | — |
| `shafaf.employer:write` | Claim a page, reply officially, manage members and settings | Yes | — |
| `shafaf.benchmarks:read` | See and download benchmark reports | — | — |
| `shafaf.benchmarks:write` | Preview coverage, order and refresh benchmark reports | — | — |
| `shafaf.data:read` | Aggregate data API for partners (after MVP) | — | — |
| `shafaf.moderation:write` | Moderation queues and decisions | — | Yes |
| `shafaf.reference:write` | Price index, exchange rates and data rollbacks | — | Yes |

## MCP tools

<p align="center"><img src="../figures/tools.svg" alt="Workflow, tools and verification" width="496"></p>

Each row names a tool and its declared class. Read the tool policy and approval steps before a change.

| Tool | Class | Activation indicated in the reference |
| --- | --- | --- |
| `shafaf.claim_company` | `critical` | No |
| `shafaf.delete_all_my_contributions` | `critical` | No |
| `shafaf.delete_answer` | `critical` | No |
| `shafaf.delete_company_review` | `critical` | No |
| `shafaf.delete_interview_experience` | `critical` | No |
| `shafaf.delete_my_contribution` | `critical` | No |
| `shafaf.export_employer_statistics` | `critical` | No |
| `shafaf.export_my_data` | `critical` | No |
| `shafaf.order_benchmark_report` | `critical` | No |
| `shafaf.pay_benchmark_report` | `critical` | No |
| `shafaf.refresh_benchmark_report` | `critical` | No |
| `shafaf.remove_company_manager` | `critical` | No |
| `shafaf.set_company_manager` | `critical` | No |
| `shafaf.share_interview_experience` | `critical` | No |
| `shafaf.update_company_review` | `critical` | No |
| `shafaf.update_interview_experience` | `critical` | No |
| `shafaf.write_company_review` | `critical` | No |
| `shafaf.answer_review` | `outward` | No |
| `shafaf.appeal_moderation` | `outward` | No |
| `shafaf.report_content` | `outward` | No |
| `shafaf.report_wrong_summary` | `outward` | No |
| `shafaf.submit_salary` | `outward` | No |
| `shafaf.suggest_company` | `outward` | No |
| `shafaf.suggest_role` | `outward` | No |
| `shafaf.update_answer` | `outward` | No |
| `shafaf.update_company_page` | `outward` | No |
| `shafaf.update_my_salary_report` | `outward` | No |
| `shafaf.calculate_future_value` | `read` | No |
| `shafaf.calculate_net_salary` | `read` | No |
| `shafaf.calculate_real_value` | `read` | No |
| `shafaf.check_benchmark_coverage` | `read` | No |
| `shafaf.check_review_text` | `read` | No |
| `shafaf.check_salary_report` | `read` | No |
| `shafaf.compare_salaries` | `read` | No |
| `shafaf.convert_currency` | `read` | No |
| `shafaf.get_advertised_salary` | `read` | No |
| `shafaf.get_appeal` | `read` | No |
| `shafaf.get_benchmark_report` | `read` | No |
| `shafaf.get_company_claim` | `read` | No |
| `shafaf.get_company_insights` | `read` | No |
| `shafaf.get_company_ratings` | `read` | No |
| `shafaf.get_company_salaries` | `read` | No |
| `shafaf.get_company_summary` | `read` | No |
| `shafaf.get_employer_settings` | `read` | No |
| `shafaf.get_employer_statistics` | `read` | No |
| `shafaf.get_exchange_rate` | `read` | No |
| `shafaf.get_interview_experience` | `read` | No |
| `shafaf.get_interview_statistics` | `read` | No |
| `shafaf.get_my_access` | `read` | No |
| `shafaf.get_my_salary_report` | `read` | No |
| `shafaf.get_my_settings` | `read` | No |
| `shafaf.get_payroll_rules` | `read` | No |
| `shafaf.get_price_index` | `read` | No |
| `shafaf.get_remote_salary` | `read` | No |
| `shafaf.get_review` | `read` | No |
| `shafaf.get_salaries` | `read` | No |
| `shafaf.get_salary_benchmark` | `read` | No |
| `shafaf.get_salary_coverage` | `read` | No |
| `shafaf.get_salary_distribution` | `read` | No |
| `shafaf.get_salary_position` | `read` | No |
| `shafaf.get_salary_trend` | `read` | No |
| `shafaf.list_benchmark_reports` | `read` | No |
| `shafaf.list_company_managers` | `read` | No |
| `shafaf.list_company_reviews` | `read` | No |
| `shafaf.list_industries` | `read` | No |
| `shafaf.list_interview_experiences` | `read` | No |
| `shafaf.list_locations` | `read` | No |
| `shafaf.list_my_companies` | `read` | No |
| `shafaf.list_my_content_reports` | `read` | No |
| `shafaf.list_my_contributions` | `read` | No |
| `shafaf.list_reviews_to_answer` | `read` | No |
| `shafaf.search_companies` | `read` | No |
| `shafaf.search_records` | `read` | No |
| `shafaf.search_roles` | `read` | No |
| `shafaf.mark_interview_helpful` | `write` | No |
| `shafaf.mark_review_helpful` | `write` | No |
| `shafaf.open_first_job_access` | `write` | No |
| `shafaf.unmark_review_helpful` | `write` | No |
| `shafaf.update_employer_settings` | `write` | No |
| `shafaf.update_my_settings` | `write` | No |

## Events

| Direction | Published contract names |
| --- | --- |
| Publishes | `shafaf.salary.submitted`, `shafaf.review.published`, `shafaf.review.removed`, `shafaf.report.ready`, `shafaf.benchmark.updated` |
| Consumes | `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked`, `core.member.removed`, `core.org.closed`, `core.product.installed`, `core.product.uninstalled`, `core.entitlement.changed`, `core.invoice.paid`, `core.document.rendered`, `core.approval.decided`, `core.job.published`, `core.job.closed`, `kadr.job.published`, `kadr.job.closed`, `niroo.job.published` |
| Webhooks | `shafaf.review.published`, `shafaf.review.removed`, `shafaf.report.ready`, `shafaf.benchmark.updated` |

Match the event identifier to the receiving record before replaying a delivery. Confirm the connection separately for this installation.

## HTTP operations

| Method | Path | Operation |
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

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md)
