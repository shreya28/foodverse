"""Train and evaluate the hybrid recommender.

Data: the synthetic simulation over the real demo catalogue (labelled synthetic) plus any real
interactions from features.user_item_interactions (training only: there are too few real students
to evaluate on).

Split: one GLOBAL time cutoff (no event after the cutoff is ever used for fitting), so there is no
leakage from the future into similarity, popularity or profiles.
  train      events before 64% of the window   -> fit, then tune weights on
  validation events between 64% and 80%        -> choose weights by NDCG@10
  test       events after 80%                  -> report (fit on everything before 80%)

Baselines on the same test set: popularity, the current rule-based preference score, content-only
and CF-only. A cold-start experiment ranks test users from their declared Food DNA alone.
"""

import itertools
import logging
from collections import Counter, defaultdict
from datetime import timedelta

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ml import registry
from app.ml.evaluation.metrics import ranking_report
from app.ml.recommendation.model import (
    ItemRow,
    declared_vector,
    interaction_matrix,
    item_matrix,
    item_similarity,
    popularity,
    score_user,
)
from app.ml.synthetic import SEED, SimData, items_from_catalogue, simulate

log = logging.getLogger("foodverse.ml.train")
GRID = {"content": [0.3, 0.5, 0.7], "cf": [0.0, 0.3, 0.6, 0.9], "popularity": [0.0, 0.1, 0.2]}
K = 10


def catalogue_rows(db: Session) -> tuple[list, list[ItemRow]]:
    from app.services.catalogue import load_items

    items = load_items(db)
    rows = [ItemRow(str(i.id), i.cuisine, i.category, i.diet, list(i.flavour_tags), i.spice_level, float(i.price), list(i.meal_slots),
                    " ".join([i.name, i.description, *(i.nutrition.ingredients if i.nutrition else [])])) for i in items]
    return items, rows


def _rank(scores: np.ndarray, item_ids: list[str], eligible: np.ndarray) -> list[str]:
    order = np.argsort(-np.where(eligible, scores, -np.inf), kind="stable")
    return [item_ids[i] for i in order if eligible[i]]


def _evaluate(sim_data: SimData, item_ids: list[str], item_vecs: np.ndarray, fit_events, eval_events, weights, extra_triples):
    users = [u.id for u in sim_data.users]
    triples = [(e.user_id, e.item_id, 1.0) for e in fit_events] + extra_triples
    X = interaction_matrix(users + sorted({t[0] for t in extra_triples}), item_ids, triples)
    S = item_similarity(X)
    pop = popularity(X)
    truth: dict[str, set[str]] = defaultdict(set)
    for e in eval_events:
        truth[e.user_id].add(e.item_id)
    diets = {i.id: i.diet for i in sim_data.items}
    veg = np.array([diets[i] == "veg" for i in item_ids])
    by_user = {u.id: u for u in sim_data.users}
    rankings = {}
    for ui, uid in enumerate(users):
        if uid not in truth:
            continue
        u = by_user[uid]
        eligible = veg if u.veg_only else np.ones(len(item_ids), dtype=bool)
        declared = declared_vector(u.declared_cuisines, [], item_vecs.shape[1])
        sc = score_user(X[ui], item_vecs, S, pop, weights, declared=declared)
        rankings[uid] = _rank(sc.ml, item_ids, eligible)
    return ranking_report(rankings, truth, ks=(5, 10)), (X, S, pop, truth)


def _rules_baseline(db_items, sim_data: SimData, item_ids: list[str], fit_events, truth) -> dict:
    """The production rule engine's preference score, given each simulated student's declared Food DNA."""
    from app.services.intent import CraveIntent
    from app.services.preference_engine import DnaView, preference_score

    by_id = {str(i.id): i for i in db_items}
    hist: dict[str, Counter] = defaultdict(Counter)
    for e in fit_events:
        hist[e.user_id][by_id[e.item_id].cuisine] += 1
    rankings = {}
    for u in sim_data.users:
        if u.id not in truth:
            continue
        dna = DnaView(cuisines=u.declared_cuisines, diet_type="vegetarian" if u.veg_only else "any", spice_level=u.spice_tol,
                      budget_min=int(u.budget * 0.5), budget_max=int(u.budget * 1.2))
        fav = {"cuisines": dict(hist[u.id]), "categories": {}}
        scored = []
        for iid in item_ids:
            it = by_id[iid]
            if u.veg_only and it.diet != "veg":
                continue
            p, _ = preference_score(it, dna, CraveIntent(), fav)
            scored.append((p, iid))
        scored.sort(key=lambda t: -t[0])
        rankings[u.id] = [iid for _, iid in scored]
    return ranking_report(rankings, truth, ks=(5, 10))


def _popularity_baseline(sim_data, item_ids, pop, truth) -> dict:
    diets = {i.id: i.diet for i in sim_data.items}
    rankings = {}
    for u in sim_data.users:
        if u.id in truth:
            eligible = np.array([(not u.veg_only) or diets[i] == "veg" for i in item_ids])
            rankings[u.id] = _rank(pop, item_ids, eligible)
    return ranking_report(rankings, truth, ks=(5, 10))


def _cold_start(sim_data, item_ids, item_vecs, pop, truth, n_users: int = 150) -> dict:
    """Students with no history: rank from declared Food DNA only (content) vs popularity."""
    diets = {i.id: i.diet for i in sim_data.items}
    users = [u for u in sim_data.users if u.id in truth][:n_users]
    content_r, pop_r = {}, {}
    zero = np.zeros(len(item_ids), dtype=np.float32)
    S0 = np.zeros((len(item_ids), len(item_ids)), dtype=np.float32)
    for u in users:
        eligible = np.array([(not u.veg_only) or diets[i] == "veg" for i in item_ids])
        sc = score_user(zero, item_vecs, S0, pop, {"content": 0.8, "cf": 0.0, "popularity": 0.2},
                        declared=declared_vector(u.declared_cuisines, [], item_vecs.shape[1]))
        content_r[u.id] = _rank(sc.ml, item_ids, eligible)
        pop_r[u.id] = _rank(pop, item_ids, eligible)
    sub = {u.id: truth[u.id] for u in users}
    return {"declared_food_dna_content": ranking_report(content_r, sub, ks=(5, 10)), "popularity": ranking_report(pop_r, sub, ks=(5, 10))}


def real_triples(db: Session) -> list[tuple[str, str, float]]:
    from app.data_engineering.aggregates import WEIGHTS

    rows = db.execute(text(f"SELECT user_id::text AS u, food_item_id::text AS i, {' + '.join(f'{w} * {c}' for c, w in WEIGHTS.items())} AS w "
                           "FROM features.user_item_interactions")).all()
    return [(f"real-{r.u}", r.i, float(r.w)) for r in rows if r.w > 0]


def train(db: Session, n_users: int = 400, days: int = 120) -> dict:
    db_items, rows = catalogue_rows(db)
    item_ids = [r.id for r in rows]
    item_vecs = item_matrix(rows)
    sim_data = simulate(items_from_catalogue(db_items), n_users=n_users, days=days)
    t_val = sim_data.start + timedelta(days=days * 0.64)
    t_test = sim_data.start + timedelta(days=days * 0.80)
    fit_v = [e for e in sim_data.events if e.at < t_val]
    val = [e for e in sim_data.events if t_val <= e.at < t_test]
    fit_t = [e for e in sim_data.events if e.at < t_test]
    test = [e for e in sim_data.events if e.at >= t_test]
    assert max(e.at for e in fit_t) < min(e.at for e in test), "temporal leakage"
    extra = real_triples(db)

    best, best_w, tried = -1.0, None, []
    for c, f, p in itertools.product(GRID["content"], GRID["cf"], GRID["popularity"]):
        w = {"content": c, "cf": f, "popularity": p}
        rep, _ = _evaluate(sim_data, item_ids, item_vecs, fit_v, val, w, extra)
        tried.append({**w, "val_ndcg@10": rep["ndcg@10"]})
        if rep["ndcg@10"] > best:
            best, best_w = rep["ndcg@10"], w
    assert best_w is not None

    hybrid, (X, S, pop, truth) = _evaluate(sim_data, item_ids, item_vecs, fit_t, test, best_w, extra)
    content_only, _ = _evaluate(sim_data, item_ids, item_vecs, fit_t, test, {"content": 1.0, "cf": 0.0, "popularity": 0.0}, extra)
    cf_only, _ = _evaluate(sim_data, item_ids, item_vecs, fit_t, test, {"content": 0.0001, "cf": 1.0, "popularity": 0.0}, extra)
    metrics = {
        "model": hybrid,
        "baselines": {
            "popularity": _popularity_baseline(sim_data, item_ids, pop, truth),
            "rules_preference_score": _rules_baseline(db_items, sim_data, item_ids, fit_t, truth),
            "content_only": content_only,
            "collaborative_only": cf_only,
        },
        "cold_start": _cold_start(sim_data, item_ids, item_vecs, pop, truth),
        "validation": {"best_weights": best_w, "best_ndcg@10": best, "grid": tried},
    }
    # Production artefact: fitted on ALL synthetic events plus real interactions.
    all_triples = [(e.user_id, e.item_id, 1.0) for e in sim_data.events] + extra
    X_all = interaction_matrix(sorted({t[0] for t in all_triples}), item_ids, all_triples)
    summary = {
        "synthetic": True,
        "note": "Evaluated on SIMULATED students over the demo catalogue; not real-world performance.",
        "seed": SEED, "synthetic_users": n_users, "days": days, "events": len(sim_data.events),
        "train_events": len(fit_t), "test_events": len(test), "items": len(item_ids),
        "real_interaction_rows_used_for_training": len(extra), "split": "global temporal 64/16/20",
    }
    mv = registry.register(
        db, "recommender",
        params={"weights": best_w, "cf_ramp": 10, "declared_weight": 2.0, "text_weight": 0.5, "k": K},
        metrics=metrics, data_summary=summary,
        arrays={"item_ids": np.array(item_ids), "item_vecs": item_vecs, "sim": item_similarity(X_all), "pop": popularity(X_all)},
    )
    from app.data_engineering.monitoring import record_feature_stats

    record_feature_stats(db, "reference")
    proposal = registry.propose_promotion(db, mv, "ndcg@10")
    log.info("recommender %s trained: test ndcg@10=%s", mv.version, hybrid["ndcg@10"])
    return {"model_id": str(mv.id), "version": mv.version, "test": hybrid, "promotion": proposal}
