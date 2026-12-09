"""Hybrid recommender: content-based + item-item collaborative filtering + popularity.

    ml_score = wc * content + wcf * ramp(n) * cf + wp * popularity      (weights tuned on validation)

  * content   cosine(user profile, item vector). Item vectors encode cuisine, category, diet,
              flavours, spice, price, meal slots and TF-IDF of description + ingredients.
              The user profile averages the items they engaged with, plus their declared Food DNA
              (so a new student with no history still gets a profile: the cold-start path).
  * cf        item-item cosine similarity learned from the user x item interaction matrix.
              ramp(n) = min(1, n / CF_RAMP) fades CF in as a student builds history.
  * popularity smoothed interaction share of each dish.

Hard constraints (diet, allergies, dislikes, price ceilings) are NOT learned: the rule engine
applies them before any score is used, so the model can only reorder safe options.
"""

from dataclasses import dataclass

import numpy as np

from app.data_engineering.contracts import CATEGORIES, CUISINES

CF_RAMP = 10
FLAVOURS = ["spicy", "mild", "tangy", "cheesy", "sweet", "crispy", "comfort", "smoky", "savoury", "fresh"]
SLOTS = ["breakfast", "lunch", "evening", "late_night"]
DIETS = ["veg", "egg", "non_veg"]


@dataclass
class ItemRow:
    id: str
    cuisine: str
    category: str
    diet: str
    flavours: list[str]
    spice: int
    price: float
    slots: list[str]
    text: str


def structured_vector(it: ItemRow) -> np.ndarray:
    v = [1.0 if it.cuisine == c else 0.0 for c in CUISINES]
    v += [1.0 if it.category == c else 0.0 for c in CATEGORIES]
    v += [1.0 if it.diet == d else 0.0 for d in DIETS]
    v += [1.0 if f in it.flavours else 0.0 for f in FLAVOURS]
    v += [1.0 if s in it.slots else 0.0 for s in SLOTS]
    v += [it.spice / 5.0, np.log1p(it.price) / np.log1p(500)]
    return np.array(v, dtype=np.float32)


def normalize(X: np.ndarray) -> np.ndarray:
    """Row-wise L2 normalisation (NumPy only, so inference never imports scikit-learn)."""
    n = np.linalg.norm(X, axis=1, keepdims=True)
    return X / np.where(n == 0, 1, n)


def item_matrix(items: list[ItemRow], text_weight: float = 0.5, max_features: int = 200) -> np.ndarray:
    from sklearn.feature_extraction.text import TfidfVectorizer  # training only
    structured = np.vstack([structured_vector(i) for i in items])
    tfidf = TfidfVectorizer(max_features=max_features, ngram_range=(1, 2), min_df=1, sublinear_tf=True)
    text = tfidf.fit_transform([i.text for i in items]).toarray().astype(np.float32) * text_weight
    return normalize(np.hstack([structured, text]))


def declared_vector(cuisines: list[str], flavours: list[str], dim: int) -> np.ndarray:
    """A pseudo-item for the student's explicit Food DNA (cuisines and flavour preferences)."""
    v = np.zeros(dim, dtype=np.float32)
    for c in cuisines:
        if c in CUISINES:
            v[CUISINES.index(c)] = 1.0
    off = len(CUISINES) + len(CATEGORIES) + len(DIETS)
    for f in flavours:
        if f in FLAVOURS:
            v[off + FLAVOURS.index(f)] = 1.0
    return v


def interaction_matrix(user_ids: list[str], item_ids: list[str], triples: list[tuple[str, str, float]]) -> np.ndarray:
    ui = {u: i for i, u in enumerate(user_ids)}
    ii = {it: i for i, it in enumerate(item_ids)}
    X = np.zeros((len(user_ids), len(item_ids)), dtype=np.float32)
    for u, it, w in triples:
        if u in ui and it in ii:
            X[ui[u], ii[it]] += w
    return np.log1p(np.clip(X, 0, None))


def item_similarity(X: np.ndarray, shrink: float = 5.0) -> np.ndarray:
    """Cosine similarity between item columns, shrunk towards 0 for items with few co-users."""
    Xn = normalize(X.T)  # items x users
    S = Xn @ Xn.T
    co = (X > 0).astype(np.float32)
    support = co.T @ co
    S = S * (support / (support + shrink))
    return S.astype(np.float32)


def popularity(X: np.ndarray, alpha: float = 1.0) -> np.ndarray:
    counts = (X > 0).sum(axis=0).astype(np.float32) + alpha
    return counts / counts.max()


def _minmax(v: np.ndarray) -> np.ndarray:
    lo, hi = float(v.min()), float(v.max())
    return (v - lo) / (hi - lo) if hi > lo else np.zeros_like(v)


@dataclass
class Scores:
    content: np.ndarray
    cf: np.ndarray
    popularity: np.ndarray
    ml: np.ndarray
    cf_weight: float


def score_user(
    history: np.ndarray,  # interaction weights for this user over items (same order as the model)
    item_vecs: np.ndarray,
    sim: np.ndarray,
    pop: np.ndarray,
    weights: dict[str, float],
    declared: np.ndarray | None = None,
    declared_weight: float = 2.0,
) -> Scores:
    n = int((history > 0).sum())
    profile = history @ item_vecs if n else np.zeros(item_vecs.shape[1], dtype=np.float32)
    if declared is not None and declared.any():
        profile = profile + declared_weight * declared / (np.linalg.norm(declared) or 1)
    norm = np.linalg.norm(profile)
    content = (item_vecs @ (profile / norm)) if norm else np.zeros(len(item_vecs), dtype=np.float32)
    content = (content + 1) / 2  # cosine -> [0, 1]
    cf = _minmax(history @ sim) if n else np.zeros(len(item_vecs), dtype=np.float32)
    ramp = min(1.0, n / CF_RAMP)
    wc, wcf, wp = weights["content"], weights["cf"] * ramp, weights["popularity"]
    total = wc + wcf + wp
    ml = (wc * content + wcf * cf + wp * pop) / total
    return Scores(content=content, cf=cf, popularity=pop, ml=ml, cf_weight=wcf / total)
