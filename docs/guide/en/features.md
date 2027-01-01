# Shafaf · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

Compare two offers for the same role and city. Enter a consistent pay period, separate fixed compensation from variable benefits and inspect how much evidence supports the local market estimate.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Read a salary range](features.md#topic-salary-distribution) | Anyone can start in Salaries. Some distribution details require access. |
| [Compare pay across locations](features.md#topic-salary-comparison) | Signed-in members with salary access open Salaries → Compare. |
| [Compare two offers](features.md#topic-offer-comparison) | Job seekers open Calculator → Compare two offers. No account is required. |
| [Estimate take-home pay](features.md#topic-pay-calculator) | Anyone can open Calculator → Net and gross pay. |
| [Compare purchasing power](features.md#topic-real-value) | Anyone can open Calculator → Real value. |
| [Set pay units and notifications](features.md#topic-account-preferences) | Sign in and open My account → Settings. |
| [Review a foreign-currency offer](features.md#topic-remote-pay) | A remote worker starts in Salaries → Remote, then opens Calculator → Currency conversion. |
| [Contribute a salary](features.md#topic-share-pay) | A signed-in contributor selects Contribute → Salary. |
| [Write an anonymous review](features.md#topic-anonymous-review) | Current or former employees sign in and open Contribute → Company review. |
| [Share an interview experience](features.md#topic-interview-review) | Sign in and open Contribute → Interview experience. Have the company name and the stages you completed ready. |
| [Claim a company page](features.md#topic-company-claim) | An authorized representative signs in with the relevant Resana organization and opens Employer → Claim. |
| [Respond to an employee review](features.md#topic-company-reply) | An authorized owner or editor opens Employer → a managed page → Reviews. |
| [Check a benchmark before ordering](features.md#topic-benchmark-coverage) | An employer with an active organization opens Employer → Benchmarks → New report. |

![Shafaf](../../images/workspace.png)

Shafaf separates individual submissions from published aggregates. Check the source, date, currency and sample coverage before comparing offers.

<a id="topic-salary-distribution"></a>

## Read a salary range

<p align="center"><img src="../figures/guide-salary-distribution.svg" alt="Read a salary range" width="496"></p>

Anyone can start in Salaries. Some distribution details require access.

### Steps

1. Choose a role, location and experience band.
2. Check the pay basis, sample size and confidence before comparing the lower quartile, median and upper quartile.

### Worked example

Ladan looks up product designer salaries in Shiraz for people with three to five years of experience. She notes the sample size beside the median.

If the range is labeled for a wider area, keep that label in the comparison sheet. A regional median cannot stand in for a city figure.

### Check the result

A wider location can replace a sparse city sample. Read the fallback label. Advertised pay and contributor reports are separate series.

> **Field note**
>
> If a city’s range seems unusually broad, read the location label and sample size. The chart may be showing a wider area.

### Related API operations and tools

- [`GET /v1/salaries`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Fsalaries)
- [`GET /v1/salaries/distribution`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Fsalaries%2Fdistribution)
- [`shafaf.get_salaries`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.get_salaries)
- [`shafaf.get_salary_distribution`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.get_salary_distribution)

[Interactive chapter](../../explore.html?lang=en#guide/salary-distribution) · [All features](features.md)

<a id="topic-salary-comparison"></a>

## Compare pay across locations

<p align="center"><img src="../figures/guide-salary-comparison.svg" alt="Compare pay across locations" width="496"></p>

Signed-in members with salary access open Salaries → Compare.

### Steps

1. Set a role, place and experience band in two or three rows.
2. Keep the role and experience constant when comparing cities.
3. Submit and read the quartiles and sample-size bands.

### Worked example

A studio can hire an illustrator in Tehran or Isfahan. Ali chooses the same role and experience band for both rows.

Compare the medians only if both rows contain enough reports. If the Isfahan figure is hidden, leave that comparison undecided.

### Check the result

The comparison uses inflation-adjusted monthly net pay. A missing figure indicates insufficient publishable data. Try a broader location.

> **Field note**
>
> If two cities look unexpectedly different, check that both rows use the same job and experience band before comparing medians.

### Related API operations and tools

- [`POST /v1/salaries/compare`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Fsalaries%2Fcompare)
- [`shafaf.compare_salaries`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.compare_salaries)

[Interactive chapter](../../explore.html?lang=en#guide/salary-comparison) · [All features](features.md)

<a id="topic-offer-comparison"></a>

## Compare two offers

<p align="center"><img src="../figures/guide-offer-comparison.svg" alt="Compare two offers" width="496"></p>

Job seekers open Calculator → Compare two offers. No account is required.

### Steps

1. For each offer, enter monthly take-home pay, guaranteed annual bonus and monthly commuting cost in toman.
2. Compare annual totals and change the commute cost to see how it affects the gap.

### Worked example

Narges enters an office offer of 50 million toman a month, a 24 million annual bonus and 3 million in monthly travel costs. The remote offer pays 48 million a month with no bonus.

With zero travel cost for remote work, the annual totals are 588 million and 576 million toman. Raising the office commute to 4 million a month makes them equal.

### Check the result

The calculation subtracts commuting costs before multiplying by twelve and adding the bonus. It makes no tax estimate. Inputs stay in the current browser tab.

> **Field note**
>
> If one total looks too high, check the bonus period. Enter the guaranteed bonus once per year and commuting costs per month.

[Interactive chapter](../../explore.html?lang=en#guide/offer-comparison) · [All features](features.md)

<a id="topic-pay-calculator"></a>

## Estimate take-home pay

<p align="center"><img src="../figures/guide-pay-calculator.svg" alt="Estimate take-home pay" width="496"></p>

Anyone can open Calculator → Net and gross pay.

### Steps

1. Choose gross to net or net to gross.
2. Enter the monthly amount and year, then calculate.
3. Inspect the tax, insurance and employer cost separately.

### Worked example

A written offer lists 60 million toman before deductions. Farid chooses gross to net, selects the offer year and enters the amount once.

Check the selected year and the deductions shown in the breakdown. If rules for that year are unavailable, ask payroll for a confirmed figure.

### Check the result

Check the effective year, source and review status of the rule set. An unreviewed table needs confirmation before payroll use.

> **Field note**
>
> If the result seems reversed, check the calculation direction. Start with gross to net when the figure you have is before deductions.

### Related API operations and tools

- [`GET /v1/reference/payroll-rules`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Freference%2Fpayroll-rules)
- [`POST /v1/calculator/net-gross`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Fcalculator%2Fnet-gross)
- [`shafaf.get_payroll_rules`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.get_payroll_rules)
- [`shafaf.calculate_net_salary`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.calculate_net_salary)

[Interactive chapter](../../explore.html?lang=en#guide/pay-calculator) · [All features](features.md)

<a id="topic-real-value"></a>

## Compare purchasing power

<p align="center"><img src="../figures/guide-real-value.svg" alt="Compare purchasing power" width="496"></p>

Anyone can open Calculator → Real value.

### Steps

1. Enter an amount and the starting and ending months.
2. Calculate the equivalent value using the price index.
3. For a future scenario, enter your own inflation assumption and horizon.

### Worked example

Azadeh wants to compare her Farvardin pay with a proposal from Mehr of the same year. She sets Farvardin as the source and Mehr as the destination.

Use the amount expressed in Mehr prices for the comparison. If either month's index is missing, keep the original figures labeled by month.

### Check the result

The historical comparison uses index data. Future amounts depend on the assumption you enter. Change it to explore a different scenario.

> **Field note**
>
> If a past comparison looks backwards, check which month is the starting point and which month is the target.

### Related API operations and tools

- [`POST /v1/calculator/real-value`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Fcalculator%2Freal-value)
- [`shafaf.calculate_real_value`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.calculate_real_value)
- [`shafaf.get_price_index`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.get_price_index)

[Interactive chapter](../../explore.html?lang=en#guide/real-value) · [All features](features.md)

<a id="topic-account-preferences"></a>

## Set pay units and notifications

<p align="center"><img src="../figures/guide-account-preferences.svg" alt="Set pay units and notifications" width="496"></p>

Sign in and open My account → Settings.

### Steps

1. Choose Today’s money or As paid then.
2. Select net or gross pay and choose toman or rial.
3. Under Notifications, choose In app, E-mail or both for each type of alert.
4. Select Save.

### Worked example

Mina wants to compare take-home pay in toman at today’s prices. She chooses Today’s money, Net and toman. She keeps all three in-app alerts and adds E-mail only for employer replies.

Open Settings again. The employer reply row should have both boxes checked. The contribution result row should have only In app checked.

### Check the result

Wait for Saved, then reopen Settings. Check the pay basis, unit and delivery channels for contribution results, employer replies and the end of full access.

> **Field note**
>
> If a figure is ten times what you expected, check whether the amount is in rial and the comparison is in toman. Match the units before comparing net and gross pay.

### Related API operations and tools

- [`GET /v1/me/settings`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Fme%2Fsettings)
- [`PATCH /v1/me/settings`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=patch+%2Fv1%2Fme%2Fsettings)
- [`shafaf.get_my_settings`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.get_my_settings)
- [`shafaf.update_my_settings`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=write+shafaf.update_my_settings)

[Interactive chapter](../../explore.html?lang=en#guide/account-preferences) · [All features](features.md)

<a id="topic-remote-pay"></a>

## Review a foreign-currency offer

<p align="center"><img src="../figures/guide-remote-pay.svg" alt="Review a foreign-currency offer" width="496"></p>

A remote worker starts in Salaries → Remote, then opens Calculator → Currency conversion.

### Steps

1. Check the original pay currency and date.
2. In the converter, select the relevant currency pair and official or market rate.
3. Enter the amount and compare its toman equivalent.

### Worked example

One remote contract offers 1,800 dollars a month and another offers 2,000. Bahar converts each amount using the same rate source and date.

The converted gap should correspond to 200 dollars at that rate. If the quote dates differ, repeat both conversions for one date.

### Check the result

Review the quoted source and date. Use the same rate basis when comparing two offers, since different exchange rates change the result.

> **Field note**
>
> If two conversions give different totals, compare the dates and choose the same rate source for both amounts.

### Related API operations and tools

- [`GET /v1/reference/fx-rates`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Freference%2Ffx-rates)
- [`POST /v1/calculator/fx`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Fcalculator%2Ffx)
- [`shafaf.get_exchange_rate`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.get_exchange_rate)
- [`shafaf.convert_currency`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.convert_currency)

[Interactive chapter](../../explore.html?lang=en#guide/remote-pay) · [All features](features.md)

<a id="topic-share-pay"></a>

## Contribute a salary

<p align="center"><img src="../figures/guide-share-pay.svg" alt="Contribute a salary" width="496"></p>

A signed-in contributor selects Contribute → Salary.

### Steps

1. Enter your role, location, experience, employment type and pay period.
2. Choose rial or toman and supply at least one net or gross amount.
3. Review any unit warning before confirming.

### Worked example

A payslip lists 540 million rials of monthly take-home pay. Sahar chooses net, monthly and toman, then enters 54 million.

In the review step, compare the amount and unit with the payslip. Go back if the preview says 540 million toman.

### Check the result

A contribution is used in aggregate salary reporting. Publication depends on sufficient distinct contributors and access rules. A new report may not immediately unlock a small sample.

> **Field note**
>
> If a unit warning appears, compare the selected currency unit with your pay slip and check the period before confirming.

### Related API operations and tools

- [`POST /v1/salary-submissions/preflight`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Fsalary-submissions%2Fpreflight)
- [`POST /v1/salary-submissions`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Fsalary-submissions)
- [`shafaf.check_salary_report`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.check_salary_report)
- [`shafaf.submit_salary`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=outward+shafaf.submit_salary)

[Interactive chapter](../../explore.html?lang=en#guide/share-pay) · [All features](features.md)

<a id="topic-anonymous-review"></a>

## Write an anonymous review

<p align="center"><img src="../figures/guide-anonymous-review.svg" alt="Write an anonymous review" width="496"></p>

Current or former employees sign in and open Contribute → Company review.

### Steps

1. Select the company, employment status and role family.
2. Describe strengths, weaknesses and suggestions.
3. Preview the public text and remove names, contact details or identifying incidents before consenting to publication.

### Worked example

A former employee describes a useful mentoring program. The first draft includes the mentor’s full name and the exact date of a private meeting.

Remove the identifying details and request a fresh preview. Check that a reader can still understand how the weekly sessions helped.

### Check the result

Resolve blocking privacy warnings manually. A suggested rewrite may be unavailable. Follow moderation and edit status in My contributions.

> **Field note**
>
> If a privacy warning remains after removing a name, look for a unique team, date or incident that could identify someone. Edit the preview manually.

### Related API operations and tools

- [`POST /v1/reviews/preview`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Freviews%2Fpreview)
- [`shafaf.check_review_text`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.check_review_text)

[Interactive chapter](../../explore.html?lang=en#guide/anonymous-review) · [All features](features.md)

<a id="topic-interview-review"></a>

## Share an interview experience

<p align="center"><img src="../figures/guide-interview-review.svg" alt="Share an interview experience" width="496"></p>

Sign in and open Contribute → Interview experience. Have the company name and the stages you completed ready.

### Steps

1. Select the company and at least one stage.
2. Choose the duration, difficulty and outcome.
3. Add any questions you remember without naming interviewers.
4. Select See the preview and remove identifying details.
5. If you agree to the content rules and anonymous publication, tick both boxes and submit.

### Worked example

After a phone screen and a technical interview at Silver Meadow, Sara received an offer in ten days. She selects both stages, 1 to 2 weeks and Offer, then adds the question about helping a new teammate through their first week.

Check that the preview describes the first-week question without revealing a person’s name. After submitting, look for the entry under Interviews. If it says In review, follow that entry instead of submitting again.

### Check the result

When you see “Received”, open My contributions → Interviews. “In review” means the submission still awaits moderation. Follow its status here to see whether it is published or needs changes.

> **Field note**
>
> If Submit stays disabled after a correction, reopen the preview and check for blocking privacy warnings. Going back to edit clears both consent boxes, so review them again.

### Related API operations and tools

- [`POST /v1/reviews/preview`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Freviews%2Fpreview)
- [`POST /v1/companies/{slug}/interviews`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Fcompanies%2F%7Bslug%7D%2Finterviews)
- [`GET /v1/me/contributions`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Fme%2Fcontributions)
- [`shafaf.share_interview_experience`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=critical+shafaf.share_interview_experience)
- [`shafaf.list_my_contributions`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.list_my_contributions)

[Interactive chapter](../../explore.html?lang=en#guide/interview-review) · [All features](features.md)

<a id="topic-company-claim"></a>

## Claim a company page

<p align="center"><img src="../figures/guide-company-claim.svg" alt="Claim a company page" width="496"></p>

An authorized representative signs in with the relevant Resana organization and opens Employer → Claim.

### Steps

1. Find the correct company.
2. Enter a work email if available and submit the claim.
3. If prompted for email verification, enter the six-digit code.

### Worked example

Two companies are listed under the same name. Tahereh checks the website, selects her employer’s page and verifies her work email.

Open the claim again. If it still needs a moderator, wait for that decision before trying to edit the page.

### Check the result

Some claims await moderator review or further evidence. Check the claim status before attempting to manage the page.

> **Field note**
>
> If you verified your work email but can’t manage the page, check the organization you selected and whether the claim still needs review.

### Related API operations and tools

- [`POST /v1/employer/claims`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Femployer%2Fclaims)
- [`POST /v1/employer/claims/{claim_id}/confirm`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Femployer%2Fclaims%2F%7Bclaim_id%7D%2Fconfirm)
- [`GET /v1/employer/claims/{claim_id}`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Femployer%2Fclaims%2F%7Bclaim_id%7D)
- [`shafaf.claim_company`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=critical+shafaf.claim_company)
- [`shafaf.get_company_claim`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.get_company_claim)

[Interactive chapter](../../explore.html?lang=en#guide/company-claim) · [All features](features.md)

<a id="topic-company-reply"></a>

## Respond to an employee review

<p align="center"><img src="../figures/guide-company-reply.svg" alt="Respond to an employee review" width="496"></p>

An authorized owner or editor opens Employer → a managed page → Reviews.

### Steps

1. Open an unanswered review, draft a response of up to 3,000 characters and check the signature.
2. Address the issue without identifying the writer.
3. Submit for review.

### Worked example

A reviewer mentions slow onboarding. The company editor drafts a reply describing the new first-week checklist and leaves out the employee’s name.

Check the response status against that review. If it is awaiting moderation, retain its reference and avoid sending a duplicate.

### Check the result

A reply goes through moderation before publication. Track its status in the queue. Company statistics show aggregate activity.

> **Field note**
>
> If your reply hasn’t appeared publicly, check its moderation status before submitting another response.

### Related API operations and tools

- [`GET /v1/employer/companies/{company_id}/reviews`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Femployer%2Fcompanies%2F%7Bcompany_id%7D%2Freviews)
- [`POST /v1/employer/companies/{company_id}/responses`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Femployer%2Fcompanies%2F%7Bcompany_id%7D%2Fresponses)
- [`GET /v1/employer/responses/{response_id}`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=get+%2Fv1%2Femployer%2Fresponses%2F%7Bresponse_id%7D)
- [`shafaf.list_reviews_to_answer`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.list_reviews_to_answer)
- [`shafaf.answer_review`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=outward+shafaf.answer_review)

[Interactive chapter](../../explore.html?lang=en#guide/company-reply) · [All features](features.md)

<a id="topic-benchmark-coverage"></a>

## Check a benchmark before ordering

<p align="center"><img src="../figures/guide-benchmark-coverage.svg" alt="Check a benchmark before ordering" width="496"></p>

An employer with an active organization opens Employer → Benchmarks → New report.

### Steps

1. Choose roles and locations.
2. Request the coverage preview and inspect exact, wider-area and empty results.
3. Review the data version and price before placing an order.

### Worked example

Before requesting a benchmark for a new office in Yazd, Mahyar previews coverage for an accountant and a support lead.

If only the accountant has local results, compare a wider area for the support role. Review that difference with the team before ordering.

### Check the result

The preview lets you refine the selection before payment. Report ordering depends on billing and data availability. Return to Benchmarks for ready reports.

> **Field note**
>
> If a location has limited coverage, compare the wider-area preview before ordering. Check which roles still have no results.

### Related API operations and tools

- [`POST /v1/employer/benchmark-reports/coverage`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=api&item=post+%2Fv1%2Femployer%2Fbenchmark-reports%2Fcoverage)
- [`shafaf.check_benchmark_coverage`](../../../apps/web/public/reference/index.html?lang=en&product=shafaf&section=tools&item=read+shafaf.check_benchmark_coverage)

[Interactive chapter](../../explore.html?lang=en#guide/benchmark-coverage) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)
