# ML architecture

Three models live in `backend/app/ml/`. All of them are trained and evaluated on **synthetic data** from `app/ml/synthetic.py` (seed 20261209, IST clock), because the prototype has no real student history. Results are labelled synthetic everywhere they appear.

```mermaid
flowchart LR
  SYN[Synthetic simulator] --> TR[Training pipelines<br/>ml.train_*]
  FEAT[(features.*)] --> TR
  TR --> EV[Evaluation vs baselines]
  EV --> REG[(ml.model_versions<br/>candidate)]
  REG -->|beats production| APR[Approval request]
  APR -->|admin approves| PROD[production]
  PROD --> SVC[Inference services]
  SVC --> API[/api/v1/ml/*, ranking, agents/]
  FB[Feedback: clicks, saves, choices] --> FEAT
```

## Models

| Model | Method | Used by |
|---|---|---|
| `recommender` | Hybrid: TF-IDF content vectors + item-item collaborative filtering + popularity. CF weight ramps with history, `min(1, n/10)`. Weights picked on a validation grid. | Ranking: `P = 0.5 × rules + 0.5 × ml` when a model is approved and `ML_RANKING_ENABLED` is true. Hard rules (diet, allergens, price cap, open now) always apply first. |
| `demand_forecast` | HistGradientBoosting (Poisson) per cuisine and hour, recursive 7-day forecast, intervals from residual quantiles | `GET /api/v1/ml/food-demand/forecast` (admin and analytics) |
| `budget_forecast` | Blend of month-to-date and recent-14-day daily spend plus a `np.polyfit` trend; robust z-score (> 3.5) flags unusual days | `GET /api/v1/ml/budget/forecast`, Pocket forecast card |

## Registry and promotion

- Artifacts are NumPy arrays saved with `np.savez_compressed` and loaded with `allow_pickle=False`. Pickle is not used anywhere.
- Training creates a **candidate**. If it beats production (or there is none), the pipeline files a `model_promotion` approval. Only an admin approval moves it to production and archives the previous one.
- Models retrain weekly (`ml.train_recommender`, `ml.train_demand`, `ml.train_budget`) or on demand from the admin dashboard.

## Inference cost

scikit-learn is imported lazily, inside training only. Inference uses NumPy, which keeps cold starts short on serverless.

## Feedback loop

`POST /api/v1/ml/recommendations/feedback` records clicked, dismissed, selected, up and down. Saves and choices also emit events. `features.refresh` rebuilds `features.user_item_interactions`, and the next training run learns from them.

Evaluation numbers: [MODEL_EVALUATION.md](MODEL_EVALUATION.md).
