# Threat model

Scope: Shafaf's three Python services, its web app and their data. Out of scope: Core, the cluster, the browser.

## Assets

1. **The author of a review or salary.** Revealing who wrote what is the worst outcome (defamation suits, firing,
   a chilling effect on the whole product).
2. **Individual figures.** In a company of thirty a precise number is one person.
3. **The integrity of published statistics** (fake data, collusion, a hostile employer buying influence).
4. **Contribution links** (`ContributorLink`), the only mapping to a person.
5. **Moderation independence.** A paid plan must not buy a removal.

## Attackers and what stops them

| Attack                                                      | Defence                                                                                                                                                                                                    | Evidence                                                                               |
| ----------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Re-identification through small cells                       | Thresholds (5 people, 3 companies; quartiles 10; company cells 5 at 50+), fall back to a wider level, rounding, sample buckets, seasons instead of times, no role or tenure in companies under 20          | `apps/analytics/tests/test_engine.py`, `apps/api/tests/integration/test_boundaries.py` |
| Differencing (submit, read, submit, read)                   | Batched republication after three new contributors, held runs, rollback by two people                                                                                                                      | engine tests, ADR 11                                                                   |
| Timing and scraping of the cells                            | 300 full-cell views a day per person, CAPTCHA then 429, sequential-reading detector locks, rate limits                                                                                                     | `services/guard.py`, integration tests                                                 |
| Author deanonymised by an employer or support               | No endpoint, MCP tool or event carries a user id, a pseudonym, an e-mail or a time; reply and claim flows never include the author; support cannot read `ContributorLink` without a reason and two people  | boundary tests, event schemas                                                          |
| Pseudonym linking across tables                             | A different keyed pseudonym for each kind of contribution                                                                                                                                                  | ADR 5, `test_boundaries`                                                               |
| Payslip or work e-mail retained                             | Payslip parsed in memory by Core with `retain: false` and the file deleted; e-mail used for the code and discarded (domain only kept)                                                                      | integration test "nothing retained"                                                    |
| Review manipulation (waves, self-reviews, solicited praise) | Wave detection every hour, one review per company per 12 months, employer accounts cannot review or vote for their own company, solicited reviews labelled                                                 | moderation tests                                                                       |
| Employer pressure (paid removal, threats)                   | No plan reaches moderation; takedown requires a second moderator; 30 reports a month per company whatever the plan; a lawful negative review is never removed                                              | policy code, runbook                                                                   |
| Prompt injection through review text                        | The AI only classifies and summarises; it never publishes or decides alone (rejection by AI only for certain spam); a summary must cite two reviews and pass a faithfulness gate or the previous one stays | `jobs/summaries.py`, moderation tests                                                  |
| Account takeover on the web                                 | OIDC code with PKCE, httpOnly session cookie, SameSite=Lax, same-origin BFF with an allow-list of paths, no token in JavaScript                                                                            | `proxy.ts`, `api/bff`                                                                  |
| Forged internal calls                                       | `/internal/v1` accepts only the product's own service client (mTLS in the cluster), never a user token                                                                                                     | `security.internal_caller` test                                                        |
| Log leaks                                                   | PII masking in logs, a daily scan, no request bodies in logs, no amounts in events                                                                                                                         | logging tests                                                                          |
| Agent abuse of `submit_salary`                              | `outward` class (approval in Core), the user's own token only, cap by contribution rules                                                                                                                   | MCP tests                                                                              |

## Residual risks

- A very small company with one dedicated reviewer can still be inferred from the text itself; the PII preview and
  the human queue reduce it, they cannot remove it. Authors are told before publishing.
- A compromised contributor key plus link key would deanonymise contribution history. The keys are separate, in Vault,
  rotated yearly (runbook); rotation needs a re-sealing job.
- Legal compulsion: Shafaf holds so little that there is little to disclose; the transparency report is the check.
