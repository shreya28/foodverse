"""Retrieval and answer evaluation.

The labelled set is built from the database at run time, so the relevance labels are facts, not
opinions written to flatter the system:
  * name lookups    "how much is <dish> at <restaurant>"  -> that dish's document
  * attribute sets  "spicy <cuisine> under ₹<p>"          -> every dish with that cuisine,
                                                             spice >= 3 and price <= p
  * guide questions (fixed list below)                     -> the guide that answers it
  * out-of-scope questions                                 -> nothing relevant (should abstain)

Metrics: precision@k, recall@k, MRR, NDCG@k over retrieval; abstention accuracy on out-of-scope
questions; citation validity and number faithfulness (every number in an answer appears in a
cited source) over answers. Scores are whatever the run produces; nothing is hard-coded.
"""

import json
import random
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.evaluation.metrics import mrr, ndcg_at_k, precision_at_k, recall_at_k
from app.models.rag import KnowledgeDocument, RagEvalRun
from app.rag import embeddings
from app.rag.answer import answer
from app.rag.retrieval import search

GUIDE_QUESTIONS = [
    ("Is FoodVerse an official Swiggy service?", "guide:about_foodverse"),
    ("Can I actually pay for or order food here?", "guide:about_foodverse"),
    ("How does Crave AI decide which dishes to recommend?", "guide:crave_ai"),
    ("What happens if no AI provider is configured?", "guide:crave_ai"),
    ("How are my allergies and dislikes used?", "guide:food_dna"),
    ("How does the Pocket budget alert threshold work?", "guide:pocket"),
    ("How is the month-end spending forecast calculated?", "guide:pocket"),
    ("Are NutriLens calorie values verified or estimates?", "guide:nutrilens"),
    ("What is Last Call and are pickups real?", "guide:last_call_and_experiences"),
    ("Are experience bookings charged?", "guide:last_call_and_experiences"),
]
OUT_OF_SCOPE = [
    "What is the capital of Australia?",
    "Explain quantum entanglement",
    "Who won the cricket world cup in 2011?",
    "How do I reset my router password?",
]
K = 5
SEED = 20261209


def build_cases(db: Session, n_lookup: int = 25) -> list[dict]:
    from app.services.catalogue import load_items

    items = load_items(db)
    docs = {d.source_key: d.id for d in db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.status == "indexed"))}
    rng = random.Random(SEED)
    cases = []
    for it in rng.sample(items, min(n_lookup, len(items))):
        key = f"catalogue:food_item:{it.id}"
        if key in docs:
            cases.append({"kind": "lookup", "query": f"How much is {it.name} at {it.restaurant.name}?", "relevant": {str(docs[key])}})
    for cuisine in sorted({i.cuisine for i in items}):
        for price in (150, 250):
            rel = {str(docs[f"catalogue:food_item:{i.id}"]) for i in items
                   if i.cuisine == cuisine and i.spice_level >= 3 and float(i.price) <= price and f"catalogue:food_item:{i.id}" in docs}
            if rel:
                cases.append({"kind": "attribute", "query": f"spicy {cuisine.replace('_', ' ')} food under ₹{price}", "relevant": rel,
                              "max_price": price})
    for q, key in GUIDE_QUESTIONS:
        if key in docs:
            cases.append({"kind": "guide", "query": q, "relevant": {str(docs[key])}})
    cases += [{"kind": "out_of_scope", "query": q, "relevant": set()} for q in OUT_OF_SCOPE]
    return cases


def run(db: Session, user_id: uuid.UUID, with_answers: bool = True) -> dict:
    cases = build_cases(db)
    per_kind: dict[str, list[dict]] = {}
    abstain_ok = abstain_n = 0
    answers = {"checked": 0, "valid_citations": 0, "numbers_faithful": 0, "by_source": {}}
    for c in cases:
        hits, _ = search(db, c["query"], user_id, k=K, max_price=c.get("max_price"))
        ranked = [str(h.document_id) for h in hits]
        if c["kind"] == "out_of_scope":
            abstain_n += 1
            abstain_ok += not ranked
            continue
        rel = c["relevant"]
        per_kind.setdefault(c["kind"], []).append({
            "p": precision_at_k(ranked, rel, K), "r": recall_at_k(ranked, rel, K), "mrr": mrr(ranked, rel), "ndcg": ndcg_at_k(ranked, rel, K)})
        if with_answers:
            a = answer(db, c["query"], user_id, k=K, max_price=c.get("max_price"))
            if a["answer_source"] == "none":
                continue
            answers["checked"] += 1
            answers["by_source"][a["answer_source"]] = answers["by_source"].get(a["answer_source"], 0) + 1
            refs = {s["ref"]: s for s in a["sources"]}
            cited = [refs[r] for r in a.get("citations", []) if r in refs]
            answers["valid_citations"] += bool(cited) and len(cited) == len(a.get("citations", []))
            text = " ".join(s["section"] + " " + s["excerpt"] for s in cited)
            src = [s for s in a["sources"] if s["ref"] in a.get("citations", [])]
            full = " ".join(_full_chunk(db, s["chunk_id"]) for s in src) or text
            # Catalogue facts (read from the database for the cited dishes) are a source too.
            cited_docs = {s["document_id"] for s in src}
            full += " " + " ".join(json.dumps(f) for f in a["facts"] if _doc_for(db, f["food_item_id"]) in cited_docs)
            full = full.replace(".0,", ",").replace(".0}", "}")
            nums = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)", re.sub(r"\[S\d+\]", "", a["answer"]))
            answers["numbers_faithful"] += all(n in full for n in nums)
    db.rollback()  # evaluation answers must not pollute the query log
    summary = {}
    allrows = [r for rows in per_kind.values() for r in rows]
    for name, rows in [("overall", allrows), *per_kind.items()]:
        n = len(rows) or 1
        summary[name] = {"cases": len(rows), f"precision@{K}": round(sum(r["p"] for r in rows) / n, 4),
                         f"recall@{K}": round(sum(r["r"] for r in rows) / n, 4), "mrr": round(sum(r["mrr"] for r in rows) / n, 4),
                         f"ndcg@{K}": round(sum(r["ndcg"] for r in rows) / n, 4)}
    metrics = {
        "retrieval": summary,
        "abstention": {"out_of_scope_cases": abstain_n, "correctly_abstained": abstain_ok},
        "answers": {**answers,
                    "citation_validity": round(answers["valid_citations"] / answers["checked"], 4) if answers["checked"] else None,
                    "number_faithfulness": round(answers["numbers_faithful"] / answers["checked"], 4) if answers["checked"] else None},
        "mode": "hybrid" if embeddings.available() else "text_only",
        "note": "Labels are derived from the demo catalogue and FoodVerse guides; this measures retrieval over demo data.",
    }
    run_row = RagEvalRun(mode=metrics["mode"], cases=len(cases), metrics=metrics)
    db.add(run_row)
    db.flush()
    return {"id": str(run_row.id), **metrics}


def _full_chunk(db: Session, chunk_id: str) -> str:
    from app.models.rag import KnowledgeChunk

    c = db.get(KnowledgeChunk, uuid.UUID(chunk_id))
    return (c.heading + " " + c.content) if c else ""


def _doc_for(db: Session, food_item_id: str) -> str | None:
    d = db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.source_key == f"catalogue:food_item:{food_item_id}"))
    return str(d) if d else None
