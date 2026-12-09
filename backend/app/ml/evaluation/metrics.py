"""Offline evaluation metrics (ranking and forecasting)."""

import math

import numpy as np


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return sum(1 for x in ranked[:k] if x in relevant) / k if k else 0.0


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return sum(1 for x in ranked[:k] if x in relevant) / len(relevant) if relevant else 0.0


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, x in enumerate(ranked[:k]) if x in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0


def mrr(ranked: list[str], relevant: set[str]) -> float:
    for i, x in enumerate(ranked):
        if x in relevant:
            return 1 / (i + 1)
    return 0.0


def ranking_report(rankings: dict[str, list[str]], truth: dict[str, set[str]], ks=(5, 10)) -> dict:
    users = [u for u in truth if truth[u] and u in rankings]
    out: dict = {"users_evaluated": len(users)}
    for k in ks:
        out[f"precision@{k}"] = round(float(np.mean([precision_at_k(rankings[u], truth[u], k) for u in users])), 4) if users else None
        out[f"recall@{k}"] = round(float(np.mean([recall_at_k(rankings[u], truth[u], k) for u in users])), 4) if users else None
        out[f"ndcg@{k}"] = round(float(np.mean([ndcg_at_k(rankings[u], truth[u], k) for u in users])), 4) if users else None
    out["mrr"] = round(float(np.mean([mrr(rankings[u], truth[u]) for u in users])), 4) if users else None
    return out


def mae(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(p))))


def rmse(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.sqrt(np.mean((np.asarray(y) - np.asarray(p)) ** 2)))
