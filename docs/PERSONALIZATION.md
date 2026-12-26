# Private, opt-in personalized ranking

Apply [004_personalization.sql](../supabase/migrations/004_personalization.sql) after 003. No additional secret or model-provider key is needed; the API checks the availability RPC before showing this section.

## User workflow
1. Sign in → My account → **Personalized priorities**, opt in to save learned ranking weights.
2. Search with hard filters, open Shortlist & compare, choose between two current eligible properties. Each informative preference updates the projected logistic pairwise ranker, recalculates ranked results and persists weights.
3. Learned priorities restore for the matching city and dataset on sign-in; the account model list also provides an explicit Apply button for the current selected scope. Manually altered sliders remain valid; learning adapts from the active weights used at comparison time.
4. View private comparison counts and pre-update decision accuracy. Disable learning to delete every stored model/event, or use Delete learned models to reset without turning off consent. Current sliders, saved searches, and saved profile preferences are separate and are not deleted by this reset.

## Model and privacy
The five-dimensional nonnegative personalized weight vector sums to 100%. Continue using the same interpretable hard-filter and uncertainty-aware ranker. Only jointly observed feature differences enter the gradient; compare valid listings within the active city and dataset. An uninformative comparison leaves the model unchanged and is not logged. Each saved event contains an unordered context (city, demo/live), chosen/rejected source IDs, signed feature delta and pre-update prediction correctness. No raw user query, office coordinate, email, password, evidence note, or third-party LLM transmission is part of this learning event.

Private `pg_learning_settings` → `pg_learning_models` (user × city × mode) → `pg_learning_events`. All tables use owner-only RLS, including for moderator accounts. API users cannot write tables directly. Transactional RPCs require affirmative consent, validate weights and delta shape, apply optimistic revision checks, support duplicate event IDs, and cap storage at 1,000 events or 100/day per account. Consent withdrawal atomically deletes models and cascades events. Direct authenticated RPC calls can still submit typed, self-controlled events to their own model; these should not be treated as independently certified labels. No cross-user training or public metrics are enabled.

Prequential comparison metric: immediately before updating weights, compare the signed pair margin under fixed defaults against the currently active weights. For an actual chosen A, a positive margin agrees, negative disagrees, zero is excluded from accuracy. This gives diagnostic per-user metrics, not an A/B experiment; pair selection, feedback noise and manual slider changes affect the observed accuracy. Demo and live usage stay separate. Missing information is not treated as a learned confirmation.

## Research benchmark
Run `python scripts/evaluate_learning_curves.py`. 100 synthetic users, five cities, 15 fictional candidates/profile, 30 held-out candidate pairs/person, comparison budgets 0/1/2/4/8; compare static, random and active pair selection. Two conditions: exact oracle and 15% simulated label flips. Paired 2,000-replicate bootstrap intervals on active-minus-static held-out pair agreement. Hard constraint audit separately checks a 10k budget and required Wi-Fi with unknown values excluded. Evaluation uses synthetic oracle relevance and held-out *pairs*, not held-out properties or actual users.

| Noise | Method (8 choices) | NDCG@5 | NDCG@10 | Pair agreement | Best in top 3 |
| --- | --- | ---: | ---: | ---: | ---: |
| 0% | Static | .9416 | .9608 | .7520 | .70 |
| 0% | Random | .9704 | .9795 | .8227 | .80 |
| 0% | Active | .9746 | .9820 | .8283 | .82 |
| 15% | Static | .9416 | .9608 | .7520 | .70 |
| 15% | Random | .9593 | .9709 | .7950 | .74 |
| 15% | Active | .9652 | .9752 | .8123 | .74 |

Active-minus-static agreement: +7.63 percentage points without noise (paired bootstrap 95% interval +4.40 to +10.70); +6.03 points with 15% flips (interval +2.63 to +9.47). No known/unknown hard constraint violations among 500 returned results audited per scenario. These intervals characterize simulation only. The oracle shares the ranker's feature definitions, the labels are simulated, and the benchmark cannot establish real-user effectiveness or statistical generalization. Active pair selection has a small observed gain over random in these runs; we have not established its statistical significance. See [full learning curves](learning_curves.json) and the earlier [baseline benchmark](evaluation.json); different profile seeds/feedback protocols produce different results.

Next real research: opt-in, user-stratified/time-separated human judgments with held-out properties and unknown-rich real listings, evaluation of latency/interaction count, robustness to incomplete observations, and an independently labeled entity-resolution dataset. No actual user labels or identities are committed.
