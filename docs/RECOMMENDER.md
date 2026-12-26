# Active preference elicitation under incomplete PG information

## Research question

Can a low-interaction, interpretable recommender infer an individual intern's trade-offs among affordability, commute, amenities, nearby places and evidence coverage, while never turning an unknown attribute into a confirmed match? The hypothesis is that active queries identify the weight vector more efficiently than random comparisons. This is a baseline research implementation, not a claim of methodological novelty.

## Pipeline

Natural-language query → validated Gemini patch or offline parser → hard-constraint gate → feature utilities → rank and explain → informative pair → explicit choice → projected logistic weight update → re-rank. No LLM-generated property facts enter the dataset. Hard violations are always excluded; unknown constraints excluded unless the user opts in.

For listing i and preferences p, active utility dimensions are rent (1 / (1 + rent / budget)), office distance (exp(-distance / scale)), amenity satisfaction, nearby-place utility (exp(-distance / 1.5 km)), and observed attribute coverage. Defaults: ₹12,000 affordability scale, 5 km commute scale. Office distances use Haversine, not travel time. Normalize active nonnegative weights to sum to one (uniform if all active weights are zero). Missing utilities use 0.35; partial evidence in amenities and nearby places is penalized in proportion to the fraction missing.

Score = clip[0,1](sum(w_k * u_ik) - 0.15 * sum(w_k * missing_fraction_ik) - 0.08 * number_unknown_hard_constraints). UI shows weighted contributions and penalties in score points. Coverage is not a reliability probability and ranking scores are not calibrated compatibility probabilities.

## Pairwise preference learning

Compute d = utility(A) - utility(B) on jointly observed values only. For the aggregate amenity/lifestyle dimensions, take the sum of comparable individual differences divided by the number of desired attributes. For unavailable comparisons, use zero difference rather than imputed evidence. Coverage is an explicit preference dimension. Assume P(A preferred to B) = sigmoid(5 * w·d). For A chosen, gradient of negative log likelihood is -5(1-P)d. Update with learning rate 0.35 and the Euclidean simplex projection (sort-and-threshold), preserving inactive weight mass relative to active mass; then normalize UI weights to 100. If all active differences are equal, the relative weights cannot be inferred and no update is made.

## Active query strategy

Among the top 50 eligible match-ranked candidates, maximize the trace of the local Fisher information on the simplex tangent space: 25 * P * (1-P) * ||d - mean(d)||². This balances a near-uncertain choice and differentiating feature contrast. Exclude previously answered unordered pairs (last 200 sent by client), require different candidates and do not suggest zero-information comparisons. User can override with a manual pair. The heuristic is local, not full Bayesian uncertainty; it does not optimize long-term expected information gain. Complexity O(n log n + M² f), where M ≤ 50 and f is the number of features/attributes; Guests use session-only weights; opted-in accounts can store city/dataset-specific weights privately (see [personalization](PERSONALIZATION.md)).

## Offline benchmark

Run `python scripts/evaluate_ranker.py`. Fixed seed 20261227; 100 synthetic profiles (20/city), randomly chosen known office hub, 15 fictional PGs/profile, independent random Dirichlet(0.65) latent preference weights across the five features. A synthetic user's ground truth is the linear utility of those latent weights with missing utility 0.35, not generated model labels. Eight explicit preference interactions per learning baseline. Thirty randomly held-out unordered pairs per user are excluded from elicitation; pairwise agreement is calculated from the final ranked order, with exact ties in oracle utility ignored. NDCG@5 uses all 15 candidates' oracle utilities as graded relevance; same candidates appear during learning, so this is not a held-out-listing test.

| Method | Mean NDCG@5 | Held-out pair agreement |
|---|---:|---:|
| Rent ascending | 0.8278 | 0.5637 |
| Distance ascending | 0.9246 | 0.6773 |
| Static default weights | 0.9519 | 0.7683 |
| Random pair feedback (8) | 0.9726 | 0.8143 |
| Active pair feedback (8) | 0.9783 | 0.8353 |

Active feedback improves agreement by 6.70 percentage points over static weights and 2.10 points over random feedback in this controlled experiment. Results are consistent with the hypothesis **under the synthetic oracle**, not proof of improvement for real users. Oracle shares feature definitions with the model, has no annotator disagreement, and represents invented listings; there are no real preference labels, confidence intervals, significance tests, or real-user A/B results. Do not claim them. Machine-readable output: [evaluation.json](evaluation.json).

Next: use opt-in verified offers and human pairwise judgments, partition by user and time, compare an embedding/reranking baseline and the current deterministic baseline, include missing-feature and active-vs-random ablations, confidence intervals and interaction-budget learning curves. Evaluate hard-constraint violation, NDCG@5, pair accuracy, interactions to satisfactory shortlist, latency and cost. Consent and avoid confidential workplace or contact data.
