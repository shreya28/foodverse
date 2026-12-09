"""Analytical and feature-layer builds. Idempotent: each run replaces a time window (or the whole
derived table) from the operational layer and the event store."""

from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings

# Weights for turning interactions into an implicit preference signal (documented in ML_ARCHITECTURE.md).
WEIGHTS = {"views": 0.5, "saves": 2.0, "clicks": 1.0, "selects": 3.0, "purchases": 3.0, "rated_up": 2.0,
           "rated_down": -2.0, "dismisses": -1.0}

DEMAND_TYPES = ("FOOD_VIEWED", "FOOD_SAVED", "RECOMMENDATION_SHOWN", "RECOMMENDATION_SELECTED")


def _tz() -> str:
    return get_settings().timezone


def refresh_demand(db: Session, days: int = 3) -> int:
    from app.models import ItemDemandHourly

    since = datetime.now(UTC) - timedelta(days=days)
    db.execute(delete(ItemDemandHourly).where(ItemDemandHourly.bucket >= since, ItemDemandHourly.is_synthetic.is_(False)))
    res = db.execute(text("""
        INSERT INTO analytics.item_demand_hourly (bucket, food_item_id, cuisine, views, saves, shown, selected, purchases, is_synthetic)
        SELECT s.b, s.fid, fi.cuisine, sum(s.views), sum(s.saves), sum(s.shown), sum(s.selected), sum(s.purchases), false
        FROM (
            SELECT date_trunc('hour', e.occurred_at AT TIME ZONE :tz) AT TIME ZONE :tz AS b,
                   (e.payload->>'food_item_id')::uuid AS fid,
                   (e.type = 'FOOD_VIEWED')::int AS views, (e.type = 'FOOD_SAVED')::int AS saves,
                   (e.type = 'RECOMMENDATION_SHOWN')::int AS shown, (e.type = 'RECOMMENDATION_SELECTED')::int AS selected,
                   0 AS purchases
            FROM events e WHERE e.occurred_at >= :since AND e.type = ANY(:types)
            UNION ALL
            SELECT date_trunc('hour', x.spent_at AT TIME ZONE :tz) AT TIME ZONE :tz, x.food_item_id, 0, 0, 0, 0, 1
            FROM expenses x WHERE x.food_item_id IS NOT NULL AND x.spent_at >= :since
        ) s JOIN food_items fi ON fi.id = s.fid
        GROUP BY s.b, s.fid, fi.cuisine
    """), {"tz": _tz(), "since": since, "types": list(DEMAND_TYPES)})
    return res.rowcount


def refresh_spend(db: Session, days: int = 45) -> int:
    since = (datetime.now(UTC) - timedelta(days=days)).date()
    db.execute(text("DELETE FROM analytics.user_spend_daily WHERE day >= :since"), {"since": since})
    res = db.execute(text("""
        INSERT INTO analytics.user_spend_daily (user_id, day, category, amount, n)
        SELECT user_id, (spent_at AT TIME ZONE :tz)::date AS day, category, sum(amount)::float, count(*)
        FROM expenses WHERE (spent_at AT TIME ZONE :tz)::date >= :since
        GROUP BY user_id, (spent_at AT TIME ZONE :tz)::date, category
    """), {"tz": _tz(), "since": since})
    return res.rowcount


def refresh_recommendation_daily(db: Session, days: int = 8) -> int:
    since = (datetime.now(UTC) - timedelta(days=days)).date()
    db.execute(text("DELETE FROM analytics.recommendation_daily WHERE day >= :since"), {"since": since})
    res = db.execute(text("""
        INSERT INTO analytics.recommendation_daily (day, source, model_version, shown, clicked, selected, dismissed, rated_up, rated_down)
        SELECT (e.occurred_at AT TIME ZONE :tz)::date,
               coalesce(r.source, e.payload->>'source', 'unknown'),
               coalesce(e.payload->>'model_version', r.breakdown->>'model_version', 'rules-v1'),
               count(*) FILTER (WHERE e.type = 'RECOMMENDATION_SHOWN'),
               count(*) FILTER (WHERE e.type = 'RECOMMENDATION_CLICKED'),
               count(*) FILTER (WHERE e.type = 'RECOMMENDATION_SELECTED'),
               count(*) FILTER (WHERE e.type = 'RECOMMENDATION_DISMISSED'),
               count(*) FILTER (WHERE e.type = 'RECOMMENDATION_RATED' AND e.payload->>'vote' = 'up'),
               count(*) FILTER (WHERE e.type = 'RECOMMENDATION_RATED' AND e.payload->>'vote' = 'down')
        FROM events e
        LEFT JOIN recommendations r ON r.id = (e.payload->>'recommendation_id')::uuid
        WHERE e.type LIKE 'RECOMMENDATION_%' AND (e.occurred_at AT TIME ZONE :tz)::date >= :since
        GROUP BY 1, 2, 3
    """), {"tz": _tz(), "since": since})
    return res.rowcount


def rebuild_interactions(db: Session) -> int:
    """Full rebuild of features.user_item_interactions from events, saved items and expenses."""
    db.execute(text("DELETE FROM features.user_item_interactions"))
    res = db.execute(text("""
        INSERT INTO features.user_item_interactions
            (user_id, food_item_id, views, saves, shown, clicks, selects, dismisses, rated_up, rated_down, purchases, last_at)
        SELECT user_id, fid, sum(views), sum(saves), sum(shown), sum(clicks), sum(selects), sum(dismisses),
               sum(up), sum(down), sum(purchases), max(at)
        FROM (
            SELECT e.user_id, (e.payload->>'food_item_id')::uuid AS fid,
                   (e.type = 'FOOD_VIEWED')::int AS views, 0 AS saves,
                   (e.type = 'RECOMMENDATION_SHOWN')::int AS shown, (e.type = 'RECOMMENDATION_CLICKED')::int AS clicks,
                   (e.type = 'RECOMMENDATION_SELECTED')::int AS selects, (e.type = 'RECOMMENDATION_DISMISSED')::int AS dismisses,
                   (e.type = 'RECOMMENDATION_RATED' AND e.payload->>'vote' = 'up')::int AS up,
                   (e.type = 'RECOMMENDATION_RATED' AND e.payload->>'vote' = 'down')::int AS down,
                   0 AS purchases, e.occurred_at AS at
            FROM events e
            WHERE e.user_id IS NOT NULL AND e.payload ? 'food_item_id'
              AND e.type IN ('FOOD_VIEWED','RECOMMENDATION_SHOWN','RECOMMENDATION_CLICKED','RECOMMENDATION_SELECTED',
                             'RECOMMENDATION_DISMISSED','RECOMMENDATION_RATED')
            UNION ALL
            SELECT r.user_id, r.food_item_id, 0, 0, 1, 0, 0, 0, 0, 0, 0, r.created_at FROM recommendations r
            WHERE NOT EXISTS (SELECT 1 FROM events e WHERE e.type = 'RECOMMENDATION_SHOWN' AND e.entity_id = r.id::text)
            UNION ALL
            SELECT f.user_id, r.food_item_id, 0, 0, 0, 0, (f.vote = 'chosen')::int, 0, (f.vote = 'up')::int, (f.vote = 'down')::int,
                   0, f.created_at
            FROM recommendation_feedback f JOIN recommendations r ON r.id = f.recommendation_id
            WHERE NOT EXISTS (SELECT 1 FROM events e WHERE e.type = 'RECOMMENDATION_RATED' AND e.entity_id = r.id::text)
            UNION ALL
            SELECT s.user_id, s.food_item_id, 0, 1, 0, 0, 0, 0, 0, 0, 0, now() FROM saved_food_items s
            UNION ALL
            SELECT x.user_id, x.food_item_id, 0, 0, 0, 0, 0, 0, 0, 0, 1, x.spent_at FROM expenses x WHERE x.food_item_id IS NOT NULL
        ) u
        JOIN users ON users.id = u.user_id
        JOIN food_items fi ON fi.id = u.fid
        GROUP BY user_id, fid
    """))
    return res.rowcount


def _signal(row) -> float:
    return sum(WEIGHTS[k] * getattr(row, k) for k in WEIGHTS)


def rebuild_user_features(db: Session) -> int:
    from app.models import FoodItem, UserFeatures, UserItemInteraction

    items = {i.id: i for i in db.scalars(select(FoodItem))}
    rows = db.scalars(select(UserItemInteraction)).all()
    by_user: dict = {}
    for r in rows:
        by_user.setdefault(r.user_id, []).append(r)
    spend = dict(db.execute(text("""
        SELECT user_id, json_build_array(coalesce(sum(amount), 0), count(DISTINCT day)) FROM analytics.user_spend_daily
        WHERE day >= (now() AT TIME ZONE :tz)::date - 30 GROUP BY user_id"""), {"tz": _tz()}).all())
    db.execute(delete(UserFeatures))
    now = datetime.now(UTC)
    for uid in set(by_user) | set(spend):
        cuisine: dict[str, float] = {}
        flavour: dict[str, float] = {}
        category: dict[str, float] = {}
        prices, weights = [], []
        for r in by_user.get(uid, []):
            item = items.get(r.food_item_id)
            w = _signal(r)
            if item is None or w <= 0:
                continue
            cuisine[item.cuisine] = cuisine.get(item.cuisine, 0) + w
            category[item.category] = category.get(item.category, 0) + w
            for f in item.flavour_tags:
                flavour[f] = flavour.get(f, 0) + w
            prices.append(float(item.price))
            weights.append(w)

        def norm(d: dict) -> dict:
            total = sum(d.values())
            return {k: round(v / total, 4) for k, v in sorted(d.items(), key=lambda kv: -kv[1])} if total else {}

        mean = std = None
        if weights:
            p, w = np.array(prices), np.array(weights)
            mean = float(np.average(p, weights=w))
            std = float(np.sqrt(np.average((p - mean) ** 2, weights=w)))
        s = spend.get(uid) or [0, 0]
        db.add(UserFeatures(
            user_id=uid, updated_at=now, cuisine_affinity=norm(cuisine), flavour_affinity=norm(flavour),
            category_affinity=norm(category), price_mean=mean, price_std=std, n_interactions=len(by_user.get(uid, [])),
            spend_30d=float(s[0]), active_days_30d=int(s[1]),
        ))
    return len(set(by_user) | set(spend))


def rebuild_item_features(db: Session) -> int:
    db.execute(text("DELETE FROM features.item_features"))
    res = db.execute(text("""
        INSERT INTO features.item_features (food_item_id, updated_at, price, popularity_7d, shown_30d, ctr_30d, select_rate_30d)
        SELECT fi.id, now(), fi.price::float,
               coalesce(sum(CASE e.type WHEN 'FOOD_VIEWED' THEN 0.5 WHEN 'FOOD_SAVED' THEN 2 WHEN 'RECOMMENDATION_CLICKED' THEN 1
                                          WHEN 'RECOMMENDATION_SELECTED' THEN 3 ELSE 0 END)
                        FILTER (WHERE e.occurred_at >= now() - interval '7 days'), 0),
               count(*) FILTER (WHERE e.type = 'RECOMMENDATION_SHOWN'),
               (count(*) FILTER (WHERE e.type = 'RECOMMENDATION_CLICKED'))::float
                   / nullif(count(*) FILTER (WHERE e.type = 'RECOMMENDATION_SHOWN'), 0),
               (count(*) FILTER (WHERE e.type = 'RECOMMENDATION_SELECTED'))::float
                   / nullif(count(*) FILTER (WHERE e.type = 'RECOMMENDATION_SHOWN'), 0)
        FROM food_items fi
        LEFT JOIN events e ON e.payload->>'food_item_id' = fi.id::text AND e.occurred_at >= now() - interval '30 days'
        GROUP BY fi.id, fi.price
    """))
    return res.rowcount
