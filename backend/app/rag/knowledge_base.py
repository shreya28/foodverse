"""The built-in knowledge base: generated from the database plus FoodVerse's own guides.

* Dish documents are generated from the catalogue (fictional demo data) and carry
  trust = "verified" because every value comes straight from the database. Nutrition is labelled
  with its own source type (verified or estimate) exactly as stored.
* Guides are the Markdown files in app/rag/knowledge/: how FoodVerse features work. No outside
  nutrition articles are included, and none are invented.
"""

from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.rag import KnowledgeDocument
from app.rag.ingest import upsert_document
from app.rag.loaders import Section, load

GUIDES = Path(__file__).parent / "knowledge"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DIET = {"veg": "vegetarian", "egg": "contains egg", "non_veg": "non-vegetarian"}


def dish_sections(item) -> list[Section]:
    r = item.restaurant
    hours = "; ".join(f"{DAYS[s.day_of_week]} {s.open_time:%H:%M}-{s.close_time:%H:%M}"
                      for s in sorted(r.schedules, key=lambda s: (s.day_of_week, s.open_time)))
    overview = (
        f"{item.name} from {r.name} ({r.area}, about {r.distance_km:g} km). {item.description}\n"
        f"Cuisine: {item.cuisine.replace('_', ' ')}. Category: {item.category}. Price: ₹{item.price:.0f}. "
        f"Diet: {DIET.get(item.diet, item.diet)}{(', ' + ', '.join(item.diet_tags)) if item.diet_tags else ''}. "
        f"Spice level {item.spice_level}/5. Flavours: {', '.join(item.flavour_tags) or 'not tagged'}. "
        f"Usually ready in about {item.prep_minutes} minutes. Served: {', '.join(item.meal_slots) or 'all day'}.\n"
        f"Restaurant hours: {hours or 'not listed'}."
    )
    secs = [Section("Overview", overview)]
    n = item.nutrition
    if n:
        label = "verified" if n.source_type == "verified" else "estimate"
        secs.append(Section("Nutrition", (
            f"Nutrition for {item.name} ({label}{': ' + n.source_note if n.source_note else ''}), per {n.serving}: "
            f"{n.calories} kcal, protein {n.protein_g:g} g, carbohydrates {n.carbs_g:g} g, fat {n.fat_g:g} g, fibre {n.fibre_g:g} g. "
            f"Ingredients: {', '.join(n.ingredients) or 'not listed'}. Allergens: {', '.join(n.allergens) or 'none listed'}."
        )))
    return secs


def sync_catalogue(db: Session) -> dict:
    from app.services.catalogue import load_items

    stats = {"created": 0, "updated": 0, "unchanged": 0, "archived": 0}
    keys = set()
    for item in load_items(db):
        key = f"catalogue:food_item:{item.id}"
        keys.add(key)
        _, outcome = upsert_document(
            db, source_key=key, title=f"{item.name} ({item.restaurant.name})", source_type="db", sections=dish_sections(item),
            category="dish", trust="verified",
            meta={"food_item_id": str(item.id), "cuisine": item.cuisine, "price": float(item.price), "diet": item.diet,
                  "spice_level": item.spice_level, "prep_minutes": item.prep_minutes,
                  "demo_data": bool(item.is_demo)},
        )
        stats[outcome] += 1
    # Dishes removed from the catalogue stop being retrievable (archived, not deleted).
    res = db.execute(update(KnowledgeDocument)
                     .where(KnowledgeDocument.source_key.like("catalogue:food_item:%"), KnowledgeDocument.source_key.not_in(keys),
                            KnowledgeDocument.status == "indexed")
                     .values(status="archived"))
    stats["archived"] = res.rowcount or 0
    return stats


def sync_guides(db: Session) -> dict:
    stats = {"created": 0, "updated": 0, "unchanged": 0}
    for path in sorted(GUIDES.glob("*.md")):
        sections = load(path.read_bytes(), "md")
        title = next((s.heading for s in sections if s.heading), path.stem.replace("_", " ").title())
        _, outcome = upsert_document(db, source_key=f"guide:{path.stem}", title=title, source_type="md", sections=sections,
                                     category="guide", meta={"file": path.name})
        stats[outcome] += 1
    return stats


def sync_all(db: Session) -> dict:
    from app.munchi.knowledge import sync_site

    return {"catalogue": sync_catalogue(db), "guides": sync_guides(db), "site": sync_site(db)}


def counts(db: Session) -> dict:
    from sqlalchemy import func

    from app.models.rag import KnowledgeChunk

    docs = dict(db.execute(select(KnowledgeDocument.status, func.count()).group_by(KnowledgeDocument.status)).all())
    chunks = db.scalar(select(func.count()).select_from(KnowledgeChunk)) or 0
    embedded = db.scalar(select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.embedding.is_not(None))) or 0
    return {"documents": docs, "chunks": chunks, "chunks_with_embeddings": embedded}
