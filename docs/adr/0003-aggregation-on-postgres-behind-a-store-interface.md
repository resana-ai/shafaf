# 3. Aggregation on PostgreSQL behind a store interface (ClickHouse optional)

Status: accepted. Deviation from the spec (ClickHouse for pseudonymised facts).

**Context.** The spec stores pseudonymised facts in ClickHouse. The local stack has none and the first year's data
is small (tens of thousands of reports).

**Decision.** `shafaf_analytics.store.Store` has two implementations: `PostgresStore` (default, schema
`shafaf_analytics`) and `ClickHouseStore` (selected by `SHAFAF_ANALYTICS_BACKEND=clickhouse` and a URL). The engine
(`engine.py`) is pure Python over rows, so both give the same cells; the anonymity tests run on the engine.

**Consequences.** Nothing is served from the analytical store: the API reads only `aggregate_cells`, which analytics
fills through `PUT /internal/v1/aggregates/{version}`. Moving to ClickHouse later is a deployment change.
