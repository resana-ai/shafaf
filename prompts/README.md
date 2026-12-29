# Prompts

Versioned prompts of Shafaf, registered with Core's AI registry at service start (`PUT /platform/v1/ai/prompts/prompts/shafaf/<name>`)
and run through `POST /platform/v1/ai/chat/completions`. Shafaf never calls a model provider and no file here names a model.

| Prompt              | Used by                                  | Rule-based fallback when no model answers                                          |
| ------------------- | ---------------------------------------- | ---------------------------------------------------------------------------------- |
| `moderate-review`   | `shafaf-moderation` (in `shafaf-ingest`) | everything goes to the human queue; only certain spam/duplicates are auto-rejected |
| `moderate-response` | `shafaf-moderation`                      | same                                                                               |
| `extract-ad-salary` | `shafaf-ingest`                          | rules only (`shafaf_common.adsalary`); unsure ads are dropped                      |
| `summarize-company` | `shafaf-api` job `summaries`             | the last valid summary stays, or the section is hidden                             |
| `anonymize-rewrite` | `shafaf-api` review preview              | no rewrite offered; the rule-based PII warning still shows                         |
| `normalize-role`    | `shafaf-api`                             | exact and fuzzy matching on the role directory, else "choose from the list"        |

`prompts/evals` holds labelled examples for three of them: `extract-ad-salary`, `normalize-role` and `anonymize-rewrite`.
`packages/py-common/tests/test_prompt_evals.py` runs the rule-based paths on them in CI; no model is needed.

Not measured yet: a model's own answers against the thresholds of spec §7. Try a new prompt version on these examples by hand before it ships.
