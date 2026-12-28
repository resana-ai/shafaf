# 5. Identity apart from content

Status: accepted. Implements spec §4 "جداسازی هویت از محتوا" and §10.

**Decision.** Contributions (`salary_submissions`, `reviews`, `interview_experiences`, votes, reports) carry no user
id. They carry `contributor_hash`: an HMAC of the user id and a purpose (`salary`, `review`, `interview`, `vote`,
`report`, `access`) under `SHAFAF_CONTRIBUTOR_KEY`, so one person has a different pseudonym for each kind of
contribution and two tables cannot be joined by pseudonym. The mapping `ContributorLink.user_id_enc` is sealed with
`SHAFAF_LINK_KEY`, a different key, and is read only (a) for the user's own contributions (recomputing the hash from
the id, not searching `user_id_enc`), (b) for a data request or deletion, (c) for an abuse check with a recorded reason and
two staff members (`/v1/ops/contributor-links/{pseudonym}/access`, written to the audit chain).

**Statistics path.** The public API never reads a contribution. `shafaf-analytics` reads an export without any id
(the test `test_internal_endpoints_refuse_users_and_the_export_carries_no_user_id`), and the API serves only
`aggregate_cells`, enforced in code by a separate repository and in the database by a read-only role.

**Consequences.** Deleting a user deletes the link first, so contributions are detached immediately; aggregates
computed earlier remain and are recomputed without the data at the next batch. Nobody, an employer included, can
map a review to a person through Shafaf.
