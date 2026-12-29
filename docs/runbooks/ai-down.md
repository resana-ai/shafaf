# No model answers

**Meaning.** Core's AI layer is unavailable (locally there is no upstream key). Nothing published by the product depends
on it: statistics, calculators and salary validation are deterministic.

**What happens.** Moderation switches to "everything to the human queue" (automatic publication off, automatic
rejection only for certain spam and duplicates by rules); the author is told review takes longer. The company summary
keeps its last valid version with its date or hides. The PII preview uses rules only and offers no rewrite.

**Do.** Staff the queue (the age column), check `core.ai.budget_exceeded` events, wait for Core. **Never** turn the AI
back into a gate for publication.
