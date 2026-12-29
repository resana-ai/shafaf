# Aggregates held

**Alert:** `shafaf_analytics_held_cells > 0` or the run result says `held_cells`.

**Meaning.** The quality gate saw more than 5% of cells move by more than 20% in real terms, or a cell broke the policy
floors (the API refuses such a cell with 422). Nothing was published; the public site still shows the previous version.

**Look.** `python -m shafaf_analytics nightly` log line `aggregates_held`; the moved cells (`/v1/ops/aggregates`).
Compare with a recent change of the price index or the exchange rate: a wrong index month is the common cause.

**Do.** If a bad input caused it (a wrong index entry), fix it with two people (`/console/reference-data`), then
`python -m shafaf_analytics nightly --force` after a person has reviewed. If the data really moved (a new raise
cycle in Farvardin), review a sample and publish with `--force`.

**Never.** Publish a cell below the thresholds by hand or edit `aggregate_cells`; roll back (two people) rather than patch.
