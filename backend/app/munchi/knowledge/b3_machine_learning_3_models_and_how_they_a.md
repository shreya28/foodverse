# Machine learning: 3 models and how they are managed

In simple words: the models learn patterns, such as "students who like this also like that" or "how busy is each cuisine at each hour", and their scores are combined with the rule engine. A new model version goes live only if it beats the current one and an admin approves it. All ML code lives in backend/app/ml/ .

Model 1 · Recommender: "which dishes will this student like?"

What it does: gives every dish a personal score for a student by blending three signals:

Content: dishes similar to what the student engaged with. Each dish becomes a vector of cuisine, category, diet, flavours, spice, price, meal slots and TF-IDF of its description and ingredients. The student's profile is the average of the dishes they engaged with plus their declared Food DNA.

Collaborative filtering: "students who liked this also liked that", using item-to-item cosine similarity learned from the student × dish interaction matrix. Its weight ramps up with history: min(1, n / 10) , so it counts fully after about 10 interactions.

Popularity: a smoothed share of interactions for each dish.

ml_score = w_content·content + w_cf·min(1, n/10)·cf + w_pop·popularity (weights tuned on validation data)

New students (cold start): with no history, the Food DNA answers alone form the profile. In testing this scored NDCG@10 0.652 against 0.466 for popularity, so onboarding answers are useful from day one.

Where it is used: in Crave AI and the Discovery agent, through the ranking engine ( services/recommendation.py ). The preference part of the score becomes 50% rules + 50% ML . Hard rules (diet, allergies, dislikes, price cap, open now) are applied first and are never learned, so ML can only reorder dishes that already passed them. It can never recommend a dish a student is allergic to.

Model 2 · Demand forecast: "how busy will each cuisine be, by hour?"

What it does: a HistGradientBoosting regressor with a Poisson loss (suited to counts) predicts orders per cuisine per hour. Inputs: hour, weekday, cuisine, the same hour yesterday and last week, and the 7-day average. It forecasts 7 days ahead recursively (each predicted hour feeds the next), with uncertainty bands from residual quantiles.

Where it is used: the admin Intelligence dashboard, via GET /api/v1/ml/food-demand/forecast . It is meant for restaurant and operations planning, not shown to students.

Model 3 · Budget forecast: "will I overspend this month?"

What it does: projects the month-end total by blending the month-to-date daily average, the last 14 days' average and a NumPy trend line ( np.polyfit ). It also gives the probability of going over budget and a safe daily spend, and flags unusual days with a robust z-score above 3.5 (for example a sudden ₹800 day). Each number comes with a plain-language explanation.

Where it is used: the forecast card in Pocket, via GET /api/v1/ml/budget/forecast .

Results (held-out test data)

Recommender approach NDCG@10 MRR Precision@5 Recall@10

Hybrid model 0.689 0.849 0.680 0.534

Collaborative only 0.671 0.868 0.659 0.517

Rules (preference score) 0.607 0.760 0.603 0.483

Content only 0.547 0.755 0.525 0.432

Popularity 0.432 0.619 0.406 0.379

Demand forecast (last 14 days held out): MAE 0.794 against 0.805 for the historical mean and 1.075 for "same hour last week". It clearly beats the seasonal baseline and only slightly beats the mean.

Budget forecast: the blend did not beat the simple month-to-date run rate (both MAE ₹383.71), and this is reported as is. Unusual-day detection scored precision 0.75 and recall 0.96 against injected spikes.

MLOps: from training to live use

Train weekly or on demand

→

Evaluate vs baselines

→

Register as candidate

→

Admin approves promotion

→

Serve NumPy only

→

Feedback clicks, saves, votes

Train with scikit-learn ( ml/training/ ), weekly through the pipelines ml.train_recommender , ml.train_demand , ml.train_budget , or from the admin dashboard.

Evaluate on a time-based split (64% train, 16% validation, 20% test: the model is always tested on the "future"), tuning blend weights on validation, and compare with baselines.

Register the result in ml.model_versions as a candidate , with its metrics.

Promote: if it beats production (or there is none), an approval request is filed. Only an admin's approval makes it production and archives the old version. Every decision is audit-logged.

Serve with NumPy only. scikit-learn is imported only during training, which keeps the serverless API small and fast to start. Models are saved as NumPy arrays and loaded with allow_pickle=False : no pickle anywhere, so a tampered model file cannot run code.

Learn from feedback: clicks, dismissals, selections and thumbs up/down are recorded ( POST /api/v1/ml/recommendations/feedback ); a pipeline rebuilds features.user_item_interactions ; the next training run learns from them.

Be upfront about three things: (1) The models learn from simulated data (seed 20261209) because there are no real student orders yet; the numbers prove the pipeline works, not real-world accuracy. (2) Until an admin approves a model, ranking is rules-only and the screen says so; in the development database all three candidates were waiting for approval, and whether any were trained and approved in production has not been confirmed.

The recommender and demand models can't be trained on Vercel (no scikit-learn there); they must be trained from a laptop pointed at the production database.

(3) The budget blend did not beat its simple baseline.

Where: ml/recommendation/model.py + service.py · ml/forecasting/demand.py · ml/budget_prediction/forecast.py · ml/training/ · ml/evaluation/metrics.py · ml/registry.py · ml/synthetic.py (simulator)

API: /api/v1/ml/recommendations , /ml/budget/forecast , /ml/food-demand/forecast ; admin: /ml/models , /ml/models/{id}/metrics , /ml/models/{name}/train
