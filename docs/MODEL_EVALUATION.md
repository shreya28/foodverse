# Model evaluation

> **All numbers below come from synthetic data.** Simulated students on the demo catalogue, generated with seed 20261209. They show that the pipeline and evaluation work, **not** how the models would perform for real students. Re-run training to reproduce them; the admin dashboard shows the latest values.

```mermaid
flowchart LR
  D[Synthetic interactions] --> S[Temporal split<br/>64% train · 16% validation · 20% test]
  S --> G[Weight grid on validation]
  G --> T[Score on test]
  T --> B[Compare with baselines]
  B --> R[(ml.model_versions.metrics)]
```

## Recommender (held-out test set, latest dev run)

| Approach | NDCG@10 | MRR | Precision@5 | Recall@10 |
|---|---|---|---|---|
| **Hybrid model** | **0.689** | 0.849 | 0.680 | 0.534 |
| Collaborative only | 0.671 | 0.868 | 0.659 | 0.517 |
| Rules (preference score) | 0.607 | 0.760 | 0.603 | 0.483 |
| Content only | 0.547 | 0.755 | 0.525 | 0.432 |
| Popularity | 0.432 | 0.619 | 0.406 | 0.379 |

Chosen weights: content 0.5, collaborative 0.3, popularity 0. The hybrid model leads on NDCG@10. Collaborative-only has a slightly higher MRR, so the gain over CF alone is small.

**New students (no history):** declared Food DNA content scores NDCG@10 0.652, against 0.466 for popularity. Onboarding answers are useful before any history exists.

## Demand forecast (last 14 days held out)

| Approach | MAE | RMSE |
|---|---|---|
| **Gradient boosting** | **0.794** | 1.360 |
| Historical mean | 0.805 | n/a |
| Seasonal naive (same hour last week) | 1.075 | n/a |

Orders per cuisine per hour. The model beats seasonal naive clearly, but beats the historical mean only slightly.

## Budget forecast (backtest on simulated months)

| Approach | MAE (₹, month total) |
|---|---|
| Blended forecast | 383.71 |
| Month-to-date run rate | 383.71 |

**The blend does not beat the simple baseline on this data.** The validation grid picked a weight with no improvement, so treat the forecast as a run-rate projection with an explanation. Unusual-day detection (robust z > 3.5) scored precision 0.75 and recall 0.96 against injected spikes.

## Promotion status

In the dev database, candidates for all three models are waiting for admin approval. None is in production. Until one is approved, ranking is rules-only and the UI says so.
