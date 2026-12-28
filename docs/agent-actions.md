# What the assistant can do in Shafaf

Printed by `python -m shafaf_api.mcp.actions`; do not edit it here. A test compares
it with the routes of the API: a new action without a tool or a reason fails.

- `read` looks. `write` changes only the person's own account or company and can be undone.
- `outward`: another person sees it, or it books or sends. It waits until the person agrees.
- `critical`: the tool does nothing. It answers with the page and what to fill in there.
- `(person)`: the route answers only a person. An agent gets the page, as for `critical`.
- `(own)`: only Resana's own assistant may do it; an outside app cannot.

| Action of the API | Tool | Class | Page |
|---|---|---|---|
| `GET /roles` | `search_roles` | read | `/salaries` |
| `GET /roles/{role_id}` | `search_roles` | read | |
| `GET /locations` | `list_locations` | read | `/salaries` |
| `GET /industries` | `list_industries` | read | `/salaries` |
| `GET /methodology` | none: a public text page, /methodology | | |
| `POST /role-suggestions` | `suggest_role` | outward | `/salaries` |
| `POST /captcha` | none: proof that a visitor is a person | | |
| `POST /captcha/solve` | none: proof that a visitor is a person | | |
| `GET /transparency` | none: a public text page, /transparency | | |
| `GET /webhook-event-types` | none: developer settings | | |
| `GET /reference/payroll-rules` | `get_payroll_rules` | read | `/calculator` |
| `GET /reference/price-index` | `get_price_index` | read | `/calculator/real-value` |
| `GET /reference/fx-rates` | `get_exchange_rate` | read | `/calculator/fx` |
| `POST /calculator/net-gross` | `calculate_net_salary` | read | |
| `POST /calculator/real-value` | `calculate_real_value` | read | `/calculator/real-value` |
| `POST /calculator/future-value` | `calculate_future_value` | read | `/calculator/real-value` |
| `POST /calculator/fx` | `convert_currency` | read | `/calculator/fx` |
| `GET /salaries` | `get_salaries` | read | `/salaries` |
| `GET /salaries/trends` | `get_salary_trend` | read | `/salaries` |
| `GET /salaries/distribution` | `get_salary_distribution` | read | `/salaries` |
| `POST /salaries/compare` | `compare_salaries` | read | `/salaries/compare` |
| `GET /salaries/position` | `get_salary_position` | read | `/salaries` |
| `GET /salaries/advertised` | `get_advertised_salary` | read | `/salaries` |
| `GET /salaries/remote` | `get_remote_salary` | read | `/salaries/remote` |
| `GET /salaries/coverage` | `get_salary_coverage` | read | `/salaries` |
| `POST /salary-submissions/preflight` | `check_salary_report` | read | `/contribute/salary` |
| `POST /salary-submissions` | `submit_salary` | outward | |
| `GET /salary-submissions/{submission_id}` | `get_my_salary_report` | read (own) | `/me/contributions` |
| `POST /salary-submissions/{submission_id}/verifications` | none: a one-time code: only the person types it | | |
| `POST /salary-submissions/{submission_id}/verifications/{verification_id}/confirm` | none: a one-time code: only the person types it | | |
| `GET /me/contributions` | `list_my_contributions` | read (own) | `/me/contributions` |
| `PATCH /me/contributions/{contribution_id}` | `update_my_salary_report` | outward (own) | `/me/contributions` |
| `DELETE /me/contributions/{contribution_id}` | `delete_my_contribution` | critical | `/me/contributions` |
| `DELETE /me/contributions` | `delete_all_my_contributions` | critical | `/me/settings` |
| `GET /me/access` | `get_my_access` | read (own) | `/me` |
| `POST /me/access/first-job` | `open_first_job_access` | write | `/me` |
| `GET /me/export` | `export_my_data` | critical (own) | `/me/settings` |
| `GET /me/content-reports` | `list_my_content_reports` | read (own) | `/me/contributions` |
| `GET /me/settings` | `get_my_settings` | read (own) | `/me/settings` |
| `PATCH /me/settings` | `update_my_settings` | write | `/me/settings` |
| `GET /companies` | `search_companies` | read | `/companies` |
| `GET /companies/{slug}` | `get_company_insights` | read | |
| `GET /companies/{slug}/ratings` | `get_company_ratings` | read | `/companies/{slug}` |
| `GET /companies/{slug}/summary` | `get_company_summary` | read | `/companies/{slug}` |
| `POST /companies/{slug}/summary/report` | `report_wrong_summary` | outward | `/companies/{slug}` |
| `GET /companies/{slug}/salaries` | `get_company_salaries` | read | `/companies/{slug}/salaries` |
| `POST /company-suggestions` | `suggest_company` | outward | `/companies` |
| `GET /companies/{slug}/reviews` | `list_company_reviews` | read | `/companies/{slug}/reviews` |
| `POST /reviews/preview` | `check_review_text` | read | `/contribute/review` |
| `POST /companies/{slug}/reviews` | `write_company_review` | critical | `/contribute/review` |
| `GET /reviews/{review_id}` | `get_review` | read | `/reviews/{review_id}` |
| `PATCH /reviews/{review_id}` | `update_company_review` | critical | `/me/contributions` |
| `DELETE /reviews/{review_id}` | `delete_company_review` | critical | `/me/contributions` |
| `PUT /reviews/{review_id}/vote` | `mark_review_helpful` | write | `/reviews/{review_id}` |
| `DELETE /reviews/{review_id}/vote` | `unmark_review_helpful` | write | `/reviews/{review_id}` |
| `GET /companies/{slug}/interviews` | `list_interview_experiences` | read | `/companies/{slug}/interviews` |
| `GET /companies/{slug}/interviews/stats` | `get_interview_statistics` | read | `/companies/{slug}/interviews` |
| `POST /companies/{slug}/interviews` | `share_interview_experience` | critical | `/contribute/interview` |
| `GET /interviews/{interview_id}` | `get_interview_experience` | read | `/interviews/{interview_id}` |
| `PATCH /interviews/{interview_id}` | `update_interview_experience` | critical | `/me/contributions` |
| `DELETE /interviews/{interview_id}` | `delete_interview_experience` | critical | `/me/contributions` |
| `PUT /interviews/{interview_id}/vote` | `mark_interview_helpful` | write | `/interviews/{interview_id}` |
| `POST /content-reports` | `report_content` | outward | `/guidelines` |
| `POST /appeals` | `appeal_moderation` | outward | `/me/contributions` |
| `GET /appeals/{appeal_id}` | `get_appeal` | read | `/me/contributions` |
| `POST /takedown-requests/contact` | none: a legal request with proof of who asks: the person fills it in on /legal/takedown | | |
| `POST /takedown-requests` | none: a legal request with proof of who asks: the person fills it in on /legal/takedown | | |
| `GET /takedown-requests/{takedown_id}` | none: a legal request with proof of who asks: the person fills it in on /legal/takedown | | |
| `POST /takedown-requests/{takedown_id}/author-responses` | none: a legal request with proof of who asks: the person fills it in on /legal/takedown | | |
| `POST /takedown-requests/{takedown_id}/appeals` | none: a legal request with proof of who asks: the person fills it in on /legal/takedown | | |
| `GET /moderation/cases` | none: Resana staff only: a person decides on /console | | |
| `GET /moderation/cases/{case_id}` | none: Resana staff only: a person decides on /console | | |
| `POST /moderation/cases/{case_id}/claim` | none: Resana staff only: a person decides on /console | | |
| `POST /moderation/cases/{case_id}/decisions` | none: Resana staff only: a person decides on /console | | |
| `GET /moderation/takedowns` | none: Resana staff only: a person decides on /console | | |
| `POST /moderation/takedowns/{takedown_id}/decisions` | none: Resana staff only: a person decides on /console | | |
| `GET /moderation/company-suggestions` | none: Resana staff only: a person decides on /console | | |
| `GET /moderation/claims` | none: Resana staff only: a person decides on /console | | |
| `POST /moderation/company-suggestions/{suggestion_id}/decisions` | none: Resana staff only: a person decides on /console | | |
| `POST /moderation/companies/merge` | none: Resana staff only: a person decides on /console | | |
| `POST /moderation/claims/{claim_id}/decisions` | none: Resana staff only: a person decides on /console | | |
| `GET /ops/price-index` | none: Resana staff only: a person decides on /console | | |
| `GET /ops/aggregates` | none: Resana staff only: a person decides on /console | | |
| `POST /ops/price-index` | none: Resana staff only: a person decides on /console | | |
| `POST /ops/price-index/{month}/approve` | none: Resana staff only: a person decides on /console | | |
| `POST /ops/aggregates/{version}/rollback` | none: Resana staff only: a person decides on /console | | |
| `POST /ops/contributor-links/{pseudonym}/access` | none: Resana staff only: a person decides on /console | | |
| `POST /employer/claims` | `claim_company` | critical (own) | `/employer/claim` |
| `POST /employer/claims/{claim_id}/confirm` | none: a one-time code: only the person types it | | |
| `GET /employer/claims/{claim_id}` | `get_company_claim` | read (person) | `/employer/claim` |
| `GET /employer/companies` | `list_my_companies` | read (own) | `/employer` |
| `PATCH /employer/companies/{company_id}` | `update_company_page` | outward (person) | `/employer` |
| `GET /employer/companies/{company_id}/members` | `list_company_managers` | read (person) | `/employer` |
| `PUT /employer/companies/{company_id}/members/{user_id}` | `set_company_manager` | critical (own) | `/employer` |
| `DELETE /employer/companies/{company_id}/members/{user_id}` | `remove_company_manager` | critical (own) | `/employer` |
| `GET /employer/settings` | `get_employer_settings` | read (person) | `/employer` |
| `PATCH /employer/settings` | `update_employer_settings` | write (person) | `/employer` |
| `GET /employer/companies/{company_id}/reviews` | `list_reviews_to_answer` | read (own) | `/employer` |
| `POST /employer/companies/{company_id}/responses` | `answer_review` | outward (own) | `/employer` |
| `GET /employer/responses/{response_id}` | `update_answer` | outward | |
| `PATCH /employer/responses/{response_id}` | `update_answer` | outward (own) | `/employer` |
| `DELETE /employer/responses/{response_id}` | `delete_answer` | critical (own) | `/employer` |
| `GET /employer/companies/{company_id}/stats` | `get_employer_statistics` | read (person) | `/employer` |
| `GET /employer/companies/{company_id}/stats/export` | `export_employer_statistics` | critical (own) | `/employer` |
| `POST /employer/benchmark-reports/coverage` | `check_benchmark_coverage` | read | `/employer/benchmarks/new` |
| `POST /employer/benchmark-reports` | `order_benchmark_report` | critical | `/employer/benchmarks/new` |
| `GET /employer/benchmark-reports` | `list_benchmark_reports` | read | `/employer/benchmarks` |
| `GET /employer/benchmark-reports/{report_id}` | `get_benchmark_report` | read | `/employer/benchmarks/{report_id}` |
| `POST /employer/benchmark-reports/{report_id}/checkout` | `pay_benchmark_report` | critical | `/employer/benchmarks/{report_id}` |
| `POST /employer/benchmark-reports/{report_id}/refresh` | `refresh_benchmark_report` | critical | `/employer/benchmarks/{report_id}` |
| `GET /employer/benchmark-reports/{report_id}/download` | none: raw file: it is downloaded on the report's page | | |
