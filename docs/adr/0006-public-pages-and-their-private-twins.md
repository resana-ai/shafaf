# 6. Public pages carry no cookie; signed-in visitors get a private twin

Status: accepted.

**Context.** Public statistics pages must be cacheable and shared (SEO, a CDN inside Iran, low-data users), while
the full data of a person with access must never sit in a shared cache.

**Decision.** `src/proxy.ts` rewrites a signed-in request for `/salaries/...` to `/p/salaries/...` (and the same for
`/en`). The public page reads no cookie and calls the API without a token; the twin sends the token, is rendered per
request, carries `Cache-Control: no-store` and `noindex`. The header's "my account" state is read in the browser from a
readable hint cookie (`shafaf_in`), never on the server.

**Consequences.** No `Vary: Cookie` cache fragmentation, no leak of full data into a shared cache, and the English
locale needs an explicit rewrite because next-intl only rewrites the default locale's bare paths (a test covers it).
