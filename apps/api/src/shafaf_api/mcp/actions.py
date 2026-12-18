"""What a person does in Shafaf's pages, for the assistant: one line, one tool (``registry.py``).

``COVERED`` and ``NO_TOOL`` name the other routes; ``tests/unit/test_agent_actions.py`` compares the
three lists with the API, and docs/agent-actions.md is printed from here by
``python -m shafaf_api.mcp.actions``.
"""

from shafaf_api.mcp import Authority
from shafaf_api.mcp.money import Amount
from shafaf_api.mcp.registry import Action, table
from shafaf_api.security import ASSISTANT_SCOPES

READ, WRITE, OUTWARD, CRITICAL = Authority
# what ties a contribution to a person, and addresses that are keys
HIDDEN = frozenset(
    {"email", "contact", "contributor_hash", "token", "checkout_url", "author_token"}
)

PAY, FIRMS = "shafaf.salaries:read", "shafaf.companies:read"
MINE_R, MINE_W = "shafaf.contributions:read", "shafaf.contributions:write"
REVIEWS = "shafaf.reviews:write"
EMPLOYER_R, EMPLOYER_W = "shafaf.employer:read", "shafaf.employer:write"
BENCH_R, BENCH_W = "shafaf.benchmarks:read", "shafaf.benchmarks:write"

FIRM, REVIEW, INTERVIEW = "/companies/{slug}", "/reviews/{review_id}", "/interviews/{interview_id}"
TOMAN, DOLLARS = (
    (("entered_unit", "toman"),),
    (("entered_unit", "usd"),),
)  # the unit the person says
PAID = (
    Amount("base_net", "net_toman", money=True, sets=TOMAN),
    Amount("base_net", "net_usd", "cents", money=True, sets=DOLLARS),
    Amount("base_gross", "gross_toman", money=True, sets=TOMAN),
    Amount("base_gross", "gross_usd", "cents", money=True, sets=DOLLARS),
    Amount("bonus_annual", "yearly_bonus_toman", "any", money=True),
)
CHANGED = (  # the report says itself whether it is for a month, a year or an hour
    Amount("base_net", "net_toman", "any", money=True),
    Amount("base_gross", "gross_toman", "any", money=True),
    Amount("bonus_annual", "yearly_bonus_toman", "any", money=True),
)
FX = (
    Amount("amount", "amount_toman", "any", sets=(("direction", "from_irr"),), needed=True),
    Amount("amount", "amount_foreign", "foreign", sets=(("direction", "to_irr"),), needed=True),
)
MINE, DESK, REPORT = "/me/contributions", "/employer", "/employer/benchmarks/{report_id}"

ACTIONS = (
    # salaries
    Action("search_roles", READ, PAY, "GET /roles", "/salaries", "Search job titles (roles) and get the id the salary tools need."),
    Action("list_locations", READ, PAY, "GET /locations", "/salaries", "List the cities and regions with salary data."),
    Action("list_industries", READ, PAY, "GET /industries", "/salaries", "List the industries that salaries and companies are sorted by."),
    Action("get_salaries", READ, PAY, "GET /salaries", "/salaries", "See what people earn in a role: middle, range and number of reports, by city, experience, industry or company size.", pays=True),
    Action("get_salary_trend", READ, PAY, "GET /salaries/trends", "/salaries", "See how pay in a role changed over time, with and without inflation.", pays=True),
    Action("get_salary_distribution", READ, PAY, "GET /salaries/distribution", "/salaries", "See how pay in a role is spread between low and high.", pays=True),
    Action("compare_salaries", READ, PAY, "POST /salaries/compare", "/salaries/compare", "Compare pay between roles, cities or experience levels.", pays=True),
    Action("get_salary_position", READ, PAY, "GET /salaries/position", "/salaries", "See where an amount stands among people in the same role.", money=(Amount("amount", "amount_toman"),), pays=True),
    Action("get_advertised_salary", READ, PAY, "GET /salaries/advertised", "/salaries", "See the pay written in job ads for a role, beside what people report.", pays=True),
    Action("get_remote_salary", READ, PAY, "GET /salaries/remote", "/salaries/remote", "See pay for remote work in foreign currency.", pays=True),
    Action("get_salary_coverage", READ, PAY, "GET /salaries/coverage", "/salaries", "See for which cities and levels of a role there is enough data."),
    Action("calculate_real_value", READ, PAY, "POST /calculator/real-value", "/calculator/real-value", "Calculate what an earlier salary is worth today after inflation.", money=(Amount("amount", "amount_toman", "any"),), pays=True),
    Action("calculate_future_value", READ, PAY, "POST /calculator/future-value", "/calculator/real-value", "Calculate what a salary will be worth later at an inflation rate.", money=(Amount("amount", "amount_toman", "any"),), pays=True),
    Action("convert_currency", READ, PAY, "POST /calculator/fx", "/calculator/fx", "Convert a salary between toman and a foreign currency.", without=("direction",), money=FX, pays=True),
    Action("get_payroll_rules", READ, PAY, "GET /reference/payroll-rules", "/calculator", "Read the tax, insurance and minimum wage rules of a year.", pays=True),
    Action("get_price_index", READ, PAY, "GET /reference/price-index", "/calculator/real-value", "Read the official price index (inflation) by month."),
    Action("get_exchange_rate", READ, PAY, "GET /reference/fx-rates", "/calculator/fx", "Read the exchange rate that Shafaf uses.", pays=True),
    # companies, reviews and interview experiences
    Action("search_companies", READ, FIRMS, "GET /companies", "/companies", "Search companies by name or industry.", row="/companies/{slug}"),
    Action("get_company_ratings", READ, FIRMS, "GET /companies/{slug}/ratings", FIRM, "See how people rate a company: pay, culture, management, balance."),
    Action("get_company_summary", READ, FIRMS, "GET /companies/{slug}/summary", FIRM, "Read the summary of what people say about a company."),
    Action("get_company_salaries", READ, FIRMS, "GET /companies/{slug}/salaries", FIRM + "/salaries", "See pay at one company by role.", pays=True),
    Action("list_company_reviews", READ, FIRMS, "GET /companies/{slug}/reviews", FIRM + "/reviews", "Read anonymous employee reviews of a company.", row="/reviews/{id}"),
    Action("get_review", READ, FIRMS, "GET /reviews/{review_id}", REVIEW, "Read one employee review and the company's answer."),
    Action("list_interview_experiences", READ, FIRMS, "GET /companies/{slug}/interviews", FIRM + "/interviews", "Read how people were interviewed at a company.", row="/interviews/{id}"),
    Action("get_interview_experience", READ, FIRMS, "GET /interviews/{interview_id}", INTERVIEW, "Read one interview experience."),
    Action("get_interview_statistics", READ, FIRMS, "GET /companies/{slug}/interviews/stats", FIRM + "/interviews", "See how hard and how long interviews at a company are."),
    Action("check_review_text", READ, REVIEWS, "POST /reviews/preview", "/contribute/review", "Check the text of a review for names or details that would give its author away. Nothing is saved."),
    Action("write_company_review", CRITICAL, REVIEWS, "POST /companies/{slug}/reviews", "/contribute/review", "Write an anonymous review of an employer. The author sends it on the page, so that no assistant knows who wrote it."),
    Action("update_company_review", CRITICAL, REVIEWS, "PATCH /reviews/{review_id}", MINE, "Edit the person's own company review."),
    Action("delete_company_review", CRITICAL, REVIEWS, "DELETE /reviews/{review_id}", MINE, "Delete the person's own company review for good."),
    Action("share_interview_experience", CRITICAL, REVIEWS, "POST /companies/{slug}/interviews", "/contribute/interview", "Share an anonymous interview experience at a company. The author sends it on the page."),
    Action("update_interview_experience", CRITICAL, REVIEWS, "PATCH /interviews/{interview_id}", MINE, "Edit the person's own interview experience."),
    Action("delete_interview_experience", CRITICAL, REVIEWS, "DELETE /interviews/{interview_id}", MINE, "Delete the person's own interview experience for good."),
    Action("mark_review_helpful", WRITE, REVIEWS, "PUT /reviews/{review_id}/vote", REVIEW, "Mark a company review as helpful.", undo="unmark_review_helpful"),
    Action("unmark_review_helpful", WRITE, REVIEWS, "DELETE /reviews/{review_id}/vote", REVIEW, "Take back the helpful mark on a review.", undo="mark_review_helpful"),
    Action("mark_interview_helpful", WRITE, REVIEWS, "PUT /interviews/{interview_id}/vote", INTERVIEW, "Mark an interview experience as helpful.", undo="take the mark back on the page"),
    Action("report_content", OUTWARD, REVIEWS, "POST /content-reports", "/guidelines", "Report a review or interview experience that breaks the rules to Resana's moderators."),
    Action("report_wrong_summary", OUTWARD, REVIEWS, "POST /companies/{slug}/summary/report", FIRM, "Report a mistake in the summary of a company's reviews."),
    Action("suggest_company", OUTWARD, REVIEWS, "POST /company-suggestions", "/companies", "Suggest a company that Shafaf does not have yet."),
    Action("suggest_role", OUTWARD, MINE_W, "POST /role-suggestions", "/salaries", "Suggest a job title that Shafaf does not have yet."),
    Action("appeal_moderation", OUTWARD, REVIEWS, "POST /appeals", MINE, "Object to a moderator's decision about the person's own text."),
    Action("get_appeal", READ, REVIEWS, "GET /appeals/{appeal_id}", MINE, "See what became of an objection to a moderator's decision."),
    # the person's own account
    Action("list_my_contributions", READ, MINE_R, "GET /me/contributions", MINE, "List the salaries, reviews and interviews the person gave, and their state.", pays=True),
    Action("get_my_salary_report", READ, MINE_R, "GET /salary-submissions/{submission_id}", MINE, "Read one salary the person reported.", pays=True),
    Action("check_salary_report", READ, MINE_W, "POST /salary-submissions/preflight", "/contribute/salary", "Check a salary before it is reported: unit, period and unusual amounts. Nothing is saved.", without=("entered_unit",), money=PAID, pays=True),
    Action("update_my_salary_report", OUTWARD, MINE_W, "PATCH /me/contributions/{contribution_id}", MINE, "Correct a salary the person reported.", undo="update_my_salary_report with the earlier amounts", current="/salary-submissions/{contribution_id}", current_scope=MINE_R, money=CHANGED, pays=True),
    Action("delete_my_contribution", CRITICAL, MINE_W, "DELETE /me/contributions/{contribution_id}", MINE, "Delete one of the person's contributions for good."),
    Action("delete_all_my_contributions", CRITICAL, MINE_W, "DELETE /me/contributions", "/me/settings", "Delete everything the person gave to Shafaf for good."),
    Action("get_my_access", READ, MINE_R, "GET /me/access", "/me", "See how much of the salary data the person can see and until when."),
    Action("open_first_job_access", WRITE, MINE_W, "POST /me/access/first-job", "/me", "Open the salary data for a person who looks for a first job and has no salary to give.", undo="it ends by itself"),
    Action("list_my_content_reports", READ, MINE_R, "GET /me/content-reports", MINE, "See what became of the person's reports about reviews."),
    Action("get_my_settings", READ, MINE_R, "GET /me/settings", "/me/settings", "Read the person's language, display and notice settings."),
    Action("update_my_settings", WRITE, MINE_W, "PATCH /me/settings", "/me/settings", "Change language, how amounts are shown, low data mode or notices.", undo="update_my_settings with the earlier values"),
    Action("export_my_data", CRITICAL, MINE_R, "GET /me/export", "/me/settings", "Download everything Shafaf keeps about the person. The file is taken on the page."),
    # employers
    Action("list_my_companies", READ, EMPLOYER_R, "GET /employer/companies", DESK, "List the companies the person manages on Shafaf."),
    Action("claim_company", CRITICAL, EMPLOYER_W, "POST /employer/claims", "/employer/claim", "Claim a company page as its employer. The person proves it with a code to a work address."),
    Action("get_company_claim", READ, EMPLOYER_R, "GET /employer/claims/{claim_id}", "/employer/claim", "See how far a claim of a company page is."),
    Action("update_company_page", OUTWARD, EMPLOYER_W, "PATCH /employer/companies/{company_id}", DESK, "Edit the public company page: website, size, cities or logo.", undo="update_company_page with the earlier values", current="/employer/companies"),
    Action("list_company_managers", READ, EMPLOYER_R, "GET /employer/companies/{company_id}/members", DESK, "List who may manage the company page."),
    Action("set_company_manager", CRITICAL, EMPLOYER_W, "PUT /employer/companies/{company_id}/members/{user_id}", DESK, "Give a person a role on the company page."),
    Action("remove_company_manager", CRITICAL, EMPLOYER_W, "DELETE /employer/companies/{company_id}/members/{user_id}", DESK, "Take away a person's role on the company page."),
    Action("list_reviews_to_answer", READ, EMPLOYER_R, "GET /employer/companies/{company_id}/reviews", DESK, "List reviews and interview experiences that the company has not answered."),
    Action("answer_review", OUTWARD, EMPLOYER_W, "POST /employer/companies/{company_id}/responses", DESK, "Answer a review in public, as the company.", undo="delete_answer"),
    Action("update_answer", OUTWARD, EMPLOYER_W, "PATCH /employer/responses/{response_id}", DESK, "Edit the company's public answer to a review.", undo="update_answer with the earlier text"),
    Action("delete_answer", CRITICAL, EMPLOYER_W, "DELETE /employer/responses/{response_id}", DESK, "Delete the company's public answer to a review for good."),
    Action("get_employer_statistics", READ, EMPLOYER_R, "GET /employer/companies/{company_id}/stats", DESK, "See how the company's ratings and visits changed."),
    Action("export_employer_statistics", CRITICAL, EMPLOYER_W, "GET /employer/companies/{company_id}/stats/export", DESK, "Export the company's statistics to a file. The person downloads it on the page."),
    Action("get_employer_settings", READ, EMPLOYER_W, "GET /employer/settings", DESK, "Read the company's notices, signature and report settings."),
    Action("update_employer_settings", WRITE, EMPLOYER_W, "PATCH /employer/settings", DESK, "Change the company's review notices, weekly digest, signature or report defaults.", undo="update_employer_settings with the earlier values"),
    Action("check_benchmark_coverage", READ, BENCH_W, "POST /employer/benchmark-reports/coverage", "/employer/benchmarks/new", "Check whether there is enough data for a salary benchmark report before it is ordered."),
    Action("order_benchmark_report", CRITICAL, BENCH_W, "POST /employer/benchmark-reports", "/employer/benchmarks/new", "Order a salary benchmark report. It can cost money, so the person orders it on the page."),
    Action("list_benchmark_reports", READ, BENCH_R, "GET /employer/benchmark-reports", "/employer/benchmarks", "List the company's salary benchmark reports.", row="/employer/benchmarks/{id}", pays=True),
    Action("get_benchmark_report", READ, BENCH_R, "GET /employer/benchmark-reports/{report_id}", REPORT, "Read a salary benchmark report.", pays=True),
    Action("pay_benchmark_report", CRITICAL, BENCH_W, "POST /employer/benchmark-reports/{report_id}/checkout", REPORT, "Pay for a salary benchmark report."),
    Action("refresh_benchmark_report", CRITICAL, BENCH_W, "POST /employer/benchmark-reports/{report_id}/refresh", REPORT, "Make a benchmark report again with new data. It can cost money."),
)  # fmt: skip

# routes behind the four tools of tools.py, or shown by another tool
COVERED = {
    "GET /roles/{role_id}": "search_roles",
    "POST /calculator/net-gross": "calculate_net_salary",
    "POST /salary-submissions": "submit_salary",
    "GET /companies/{slug}": "get_company_insights",
    "GET /employer/responses/{response_id}": "update_answer",
}
_CODE = "a one-time code: only the person types it"
_LEGAL = "a legal request with proof of who asks: the person fills it in on /legal/takedown"
_STAFF = "Resana staff only: a person decides on /console"
NO_TOOL = {
    "GET /methodology": "a public text page, /methodology",
    "GET /transparency": "a public text page, /transparency",
    "POST /captcha": "proof that a visitor is a person",
    "POST /captcha/solve": "proof that a visitor is a person",
    "GET /webhook-event-types": "developer settings",
    "POST /salary-submissions/{submission_id}/verifications": _CODE,
    "POST /salary-submissions/{submission_id}/verifications/{verification_id}/confirm": _CODE,
    "POST /employer/claims/{claim_id}/confirm": _CODE,
    "GET /employer/benchmark-reports/{report_id}/download": "raw file: it is downloaded on the report's page",
    "POST /takedown-requests/contact": _LEGAL,
    "POST /takedown-requests": _LEGAL,
    "GET /takedown-requests/{takedown_id}": _LEGAL,
    "POST /takedown-requests/{takedown_id}/author-responses": _LEGAL,
    "POST /takedown-requests/{takedown_id}/appeals": _LEGAL,
    "GET /moderation/cases": _STAFF,
    "GET /moderation/cases/{case_id}": _STAFF,
    "POST /moderation/cases/{case_id}/claim": _STAFF,
    "POST /moderation/cases/{case_id}/decisions": _STAFF,
    "GET /moderation/takedowns": _STAFF,
    "POST /moderation/takedowns/{takedown_id}/decisions": _STAFF,
    "GET /moderation/company-suggestions": _STAFF,
    "GET /moderation/claims": _STAFF,
    "POST /moderation/company-suggestions/{suggestion_id}/decisions": _STAFF,
    "POST /moderation/companies/merge": _STAFF,
    "POST /moderation/claims/{claim_id}/decisions": _STAFF,
    "GET /ops/price-index": _STAFF,
    "GET /ops/aggregates": _STAFF,
    "POST /ops/price-index": _STAFF,
    "POST /ops/price-index/{month}/approve": _STAFF,
    "POST /ops/aggregates/{version}/rollback": _STAFF,
    "POST /ops/contributor-links/{pseudonym}/access": _STAFF,
}
# Scopes that no agent has yet: these tools answer "Missing scope" until the user allows the rows in
# reports/access-changes.md; then set ``agent: true`` in product.yaml and take the scope out here.
WAITING = frozenset({REVIEWS, BENCH_R, BENCH_W})

# Open to Resana's own assistant alone (the owner's yes of 24 December 2026): these scopes, and
# these tools of routes that otherwise answer only a person.
OURS: frozenset[str] = ASSISTANT_SCOPES

# Not part of that yes, or a route that answers only a person: an agent gets the page and what to
# fill in there, until the owner allows it (a row in reports/access-changes.md).
PERSON: frozenset[str] = frozenset(
    {
        "get_company_claim",
        "update_company_page",
        "list_company_managers",
        "get_employer_statistics",
        "get_employer_settings",
        "update_employer_settings",
    }
)


def document() -> str:
    from shafaf_api.mcp.tools import CATALOG

    classes = {name: authority.value for name, (authority, _) in CATALOG.items()}
    return table("Shafaf", ACTIONS, COVERED, NO_TOOL, classes, PERSON, OURS)


if __name__ == "__main__":
    import sys

    sys.stdout.write(document())
