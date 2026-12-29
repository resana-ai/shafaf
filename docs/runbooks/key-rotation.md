# Rotating the contributor and link keys

`SHAFAF_CONTRIBUTOR_KEY` derives every pseudonym; `SHAFAF_LINK_KEY` seals the mapping. They are separate on purpose.

1. Add the new link key as `SHAFAF_LINK_KEY_NEXT`; run the re-sealing job (reads each `user_id_enc` with the old key,
   writes it with the new one) in batches; swap and remove the old key.
2. Rotating the contributor key changes every pseudonym: recompute `contributor_hash` for the user's contributions from
   the (re-sealed) links in the same job, in one transaction per user, so editing and deleting keep working.
3. Record the rotation in the audit chain. Do it in a maintenance window and keep the previous keys for 30 days in Vault.
