# Integration requests

What Shafaf needs from the shared Core and from other repositories, and how its side was tested. Shafaf never edits
another repository; the coordinator applies these.

## Resana Core v2

1. **A companies module in the Platform API** (`GET /platform/v1/companies?q=`, `core.company.updated`/`verified`).
   Shafaf's spec (§9) links a company page to a Core company and takes automatic claim approval and domain
   verification from it. Core v2 has no such route (only the public board's `/companies/{slug}` page) and publishes
   no `core.company.*` events. _Shafaf's side:_ behind `SHAFAF_CORE_COMPANIES` (off). Until then it keeps its own
   company registry, `core_company_id` stays empty, and a claim is a code to a work e-mail on the company's domain,
   then a moderator. _Test:_ `apps/api/tests/integration/test_takedown_employer_reports.py` covers the claim flow
   with the in-process stand-in; with the flag on, the handler of `core.company.verified` approves a waiting claim.
2. **`core.skills` normaliser for roles** (`POST /skills/normalize` needs `core.talent:read`, which is for talent
   search). Shafaf resolves roles against its own `RoleRef` snapshot (exact and fuzzy, Finglish included) and does not
   call it. A taxonomy export route (`GET /reference/skills`) would let the snapshot be refreshed from Core.
   _Shafaf's side:_ `role_suggestions` queue endpoint exists (`POST /v1/role-suggestions`).
3. **Approval cards for product tools.** Core's gateway builds the card of an `outward` tool from the call's
   arguments ("agent wants to run shafaf.submit_salary"). The spec wants Shafaf's own text on the card (the amount in
   toman and Persian digits, and the sentence "recorded anonymously, only affects aggregate statistics, deletable from
   /me"). A way for a product to supply `summary`/`summary_i18n` for a tool (a `describe` call or manifest templates
   per tool) would close this. _Shafaf's side:_ `mcp.tools.card_text()` renders exactly that text and is used when the
   tool is called without Core's gateway.
4. **Checkout for a benchmark report** (`POST /checkout-sessions`, `core.invoice.paid`). Shafaf orders reports through
   `SHAFAF_BILLING_MODE=checkout|entitlement|dev`; `dev` marks them paid at once. A real run needs the plan items
   `shafaf-benchmark-single` and the Kadr-style `checkout-sessions` shape documented for products. _Test:_
   `core.invoice.paid` handler with a stub payload (integration test).
5. **`core.consent` grants for the contribution terms** (`POST /grants`) are not used yet: the consent the author
   gives is stored with the contribution (terms accepted, anonymous publication accepted). If Core wants it as a
   grant with a signed text snapshot, the call is one line in `services/content.py`.

## Other repositories

| Repo                                      | Change                                                                                                                                                                                      | Why                                                    |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| `kadr-temp` / `niroo-temp`                | A pipeline step "suggest a pay range" calling `shafaf.get_salary_benchmark` (role, location, experience band) and showing the rounded range or percentiles depending on the caller's token. | Spec §9: Kadr/Niroo use benchmarks when writing a job. |
| `fori-temp`, `moaref-temp`, `pazira-temp` | None.                                                                                                                                                                                       | Optional links only.                                   |
| Core Copilot                              | A skill "what is this offer worth?" that calls `shafaf.calculate_net_salary` and `shafaf.get_salary_benchmark`.                                                                             | Jooya/Separ flows of the stack README.                 |
| `ecosystem/` companion allow-list         | Allow `shafaf` as an advertised product and its four tools.                                                                                                                                 | Companion listing.                                     |

## How Shafaf's side was tested

- `apps/api/tests/unit/test_core_scopes.py`: every Platform API call of the client exists in Core's route table and
  the manifest's `shafaf` client holds the scope of each and no more.
- `apps/api/tests/unit/test_platform_client_v2.py`: the request shapes Core v2 documents (subject shape, idempotency
  keys, audit actor, policy fields).
- `scripts/live_check.py`: sign-in through Core, token accepted, membership through `/authz/check`, two read tools,
  `submit_salary` through the approval path, events in Redpanda.
