# 11. Batched publication defends against differencing

Status: accepted. Implements spec §10 table and the acceptance item "adding a contribution up to the batch changes
nothing published".

A cell is republished at most daily and only after three new contributors; the published percentile is rounded
(500,000 toman, or about 1% above 50 million); sample sizes are buckets; a median needs five distinct contributors and
three companies, quartiles ten, a company-level cell five contributors at a company of fifty or more. Before a run
publishes, the engine compares the new version with the old: if the median of more than 5% of cells moves by more than
20% in real terms, publication is held and a moderator of data is told (`held_cells`). A version can be rolled back by
two people (`/v1/ops/aggregates/{version}/rollback`). No data of ClickHouse or the pseudonymised facts is ever served
directly.
