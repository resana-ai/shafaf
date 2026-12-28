# 4. Role, company and review search on PostgreSQL (OpenSearch optional)

Status: accepted. Deviation from the spec (OpenSearch).

**Decision.** `shafaf_api.services.search` has a Postgres implementation (normalised search keys, trigram and prefix
matching over `search_text`, a Finglish transliteration table) and an OpenSearch adapter selected by
`SHAFAF_SEARCH_BACKEND`. Persian normalisation (ی/ي, ک/ك, half-space, digits) happens in `shafaf_common.persian`,
once, for both the index and the query, so «برنامه نویس», «برنامه‌نويس» and "barname nevis" give one result.

**Consequences.** No extra stateful service to run for the MVP; the acceptance item about equal results is a unit test.
