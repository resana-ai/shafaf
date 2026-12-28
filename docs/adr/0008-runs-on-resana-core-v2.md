# 8. Runs on Resana Core v2

Status: accepted.

**Decision.** Shafaf registers through `deploy/resana/product.yaml` (generated from the code), not by calling
`PUT /platform/v1/products/shafaf` at start-up (that code path stays, off by default).

- **Tokens.** People's tokens carry `aud` `["shafaf", "resana"]` and an `orgs` claim; the API accepts either audience
  (`SHAFAF_OIDC_EXTRA_AUDIENCES`). Core's MCP gateway calls `/mcp` with an RFC 8693 exchanged token
  (`token_type: exchanged`, `act: {sub: resana-core, run, agent}`): the API treats it as the person acting, records
  `act` in the audit meta, and does not ask Core for a second approval (the gateway already ran policy and, for an
  outward tool, the approval).
- **Calls.** `/authz/check` uses `{subject: "user:<id>", relation, object: "org:<id>"}`; notifications, messages,
  usage and renders carry an `Idempotency-Key`; the audit actor is an object; `/policies/check` names `tool_class`.
  Limits of `-1` mean unlimited. `unit tests` hold each call to Core's route table and the service client's scopes to
  what is called.
- **Events.** Every event carries `tenantid` (the org, or `public`); contracts are whole-CloudEvent schemas that
  Core's checker validates; contracts of consumed events are copies in `contracts/events/consumed/`.
- **Cookies** are `shafaf_session`, `shafaf_org`, `shafaf_oidc`, `shafaf_in`: never Core's names.
- **Vendored Core** at `platform/core` (`python platform/core/scripts/vendor.py --check` in CI).

**Not available in Core v2** (see `docs/integration-requests.md`): a companies module and `core.company.*` events.
