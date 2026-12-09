"""Batch ingestion: schema diff -> clean -> validate -> dedupe -> fingerprint -> apply.

Used by the scheduled demo-catalogue pipeline, the admin REST endpoint and the CLI. Invalid records
go to `ingest.quarantined_records` with the reasons; schema differences go to
`ingest.schema_observations`. No database schema is ever changed by ingestion.
"""

import logging
from datetime import UTC, datetime
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.data_engineering.contracts import SOURCES, FoodItemRecord, SurplusListingRecord
from app.data_engineering.processing import clean_food_item, clean_surplus, fingerprint, natural_key, slugify

log = logging.getLogger("foodverse.ingest")
MAX_BATCH = 500


def _now() -> datetime:
    return datetime.now(UTC)


def _observe(db: Session, source: str, field: str, change: str, breaking: bool, sample: str) -> None:
    from app.models import SchemaObservation

    stmt = insert(SchemaObservation).values(source=source, field=field, change=change, breaking=breaking, sample=sample[:200])
    stmt = stmt.on_conflict_do_update(
        index_elements=["source", "field", "change"], set_={"seen_count": SchemaObservation.seen_count + 1}
    )
    db.execute(stmt)


def _accepted_fields(db: Session, source: str) -> set[str]:
    """Extra fields an administrator has reviewed and accepted (they are dropped, not loaded)."""
    from app.models import SchemaObservation

    return set(db.scalars(select(SchemaObservation.field).where(
        SchemaObservation.source == source, SchemaObservation.change == "added", SchemaObservation.status == "accepted"
    )))


def _schema_diff(db: Session, source: str, raw: dict, accepted: set[str]) -> tuple[dict, list[str]]:
    contract = SOURCES[source].contract
    fields = set(contract.model_fields)
    extra = [k for k in raw if k not in fields]
    for k in extra:
        if k not in accepted:
            _observe(db, source, k, "added", False, repr(raw[k]))
    missing = [k for k, f in contract.model_fields.items() if f.is_required() and k not in raw]
    for k in missing:
        _observe(db, source, k, "missing_required", True, "")
    return {k: v for k, v in raw.items() if k in fields}, extra


def _quarantine(db: Session, source: str, key: str, raw: dict, reason: str, errors: list) -> None:
    from app.models import QuarantinedRecord

    db.add(QuarantinedRecord(source=source, natural_key=key[:160], raw=raw, reason=reason, errors=errors[:20]))


def _errors(exc: ValidationError) -> list[dict]:
    return [{"field": ".".join(str(p) for p in e["loc"]), "type": e["type"], "message": e["msg"]} for e in exc.errors()]


def _apply_food_item(db: Session, rec: FoodItemRecord) -> str:
    from app.models import FoodItem, NutritionInformation, Restaurant

    rest = db.scalar(select(Restaurant).where(Restaurant.slug == rec.restaurant_slug))
    if rest is None:
        raise LookupError(f"unknown restaurant {rec.restaurant_slug!r}")
    slug = f"{rec.restaurant_slug}-{slugify(rec.name)}"
    item = db.scalar(select(FoodItem).where(FoodItem.slug == slug))
    created = item is None
    if created:
        item = FoodItem(restaurant_id=rest.id, slug=slug, is_demo=SOURCES["catalogue.food_items"].mode == "demo")
        db.add(item)
    item.name, item.description, item.cuisine, item.category = rec.name, rec.description, rec.cuisine, rec.category
    item.price, item.image_url, item.diet = Decimal(str(rec.price)), str(rec.image_url), rec.diet
    item.diet_tags, item.flavour_tags, item.spice_level = rec.diet_tags, rec.flavour_tags, rec.spice_level
    item.prep_minutes, item.meal_slots, item.demo_rating = rec.prep_minutes, list(rec.meal_slots), rec.rating
    if rec.nutrition is not None:
        n = item.nutrition or NutritionInformation()
        for k, v in rec.nutrition.model_dump().items():
            setattr(n, k, v)
        item.nutrition = n
    return "inserted" if created else "updated"


def _apply_surplus(db: Session, rec: SurplusListingRecord) -> str:
    from app.models import FoodItem, Restaurant, SurplusListing

    rest = db.scalar(select(Restaurant).where(Restaurant.slug == rec.restaurant_slug))
    if rest is None:
        raise LookupError(f"unknown restaurant {rec.restaurant_slug!r}")
    start, until = datetime.fromisoformat(rec.collect_from), datetime.fromisoformat(rec.collect_until)
    if until <= start:
        raise ValueError("collect_until must be after collect_from")
    item = db.scalar(select(FoodItem).where(FoodItem.restaurant_id == rest.id, FoodItem.name == rec.item_name)) if rec.item_name else None
    db.add(SurplusListing(
        restaurant_id=rest.id, food_item_id=item.id if item else None, title=rec.title, description=rec.description,
        image_url=str(rec.image_url), original_price=Decimal(str(rec.original_price)),
        discounted_price=Decimal(str(rec.discounted_price)), quantity_total=rec.quantity_total,
        collect_from=start, collect_until=until, best_before=until, is_demo=True,
    ))
    return "inserted"


CLEANERS = {"catalogue.food_items": clean_food_item, "last_call.listings": clean_surplus}
APPLIERS = {"catalogue.food_items": _apply_food_item, "last_call.listings": _apply_surplus}


def ingest(db: Session, source: str, records: list[dict]) -> dict:
    """Ingest one batch. Commits nothing: the caller (pipeline runner or endpoint) owns the transaction."""
    from app.models import IngestedRecord

    spec = SOURCES[source]
    if len(records) > MAX_BATCH:
        raise ValueError(f"batch too large ({len(records)} > {MAX_BATCH})")
    stats = {"received": len(records), "valid": 0, "quarantined": 0, "duplicates_in_batch": 0, "unchanged": 0,
             "inserted": 0, "updated": 0, "schema_flags": 0, "notes": 0}
    accepted = _accepted_fields(db, source)
    seen: dict[str, dict] = {}
    for raw in records:
        if not isinstance(raw, dict):
            _quarantine(db, source, "", {"value": str(raw)[:500]}, "validation", [{"message": "record is not an object"}])
            stats["quarantined"] += 1
            continue
        trimmed, extra = _schema_diff(db, source, raw, accepted)
        stats["schema_flags"] += len([e for e in extra if e not in accepted])
        cleaned, notes = CLEANERS[source](trimmed)
        stats["notes"] += len(notes)
        key = natural_key(source, cleaned)
        try:
            rec = spec.contract.model_validate(cleaned)
        except ValidationError as exc:
            errs = _errors(exc)
            breaking = any(e["type"] == "missing" for e in errs)
            _quarantine(db, source, key, raw, "schema_breaking" if breaking else "validation", errs)
            stats["quarantined"] += 1
            continue
        if key in seen:
            stats["duplicates_in_batch"] += 1  # last one wins
        seen[key] = {"rec": rec, "raw": raw}
    for key, item in seen.items():
        rec = item["rec"]
        digest = fingerprint(rec.model_dump(mode="json"))
        prev = db.get(IngestedRecord, (source, key))
        if prev is not None and prev.content_hash == digest:
            prev.last_seen_at = _now()
            stats["unchanged"] += 1
            stats["valid"] += 1
            continue
        try:
            with db.begin_nested():
                outcome = APPLIERS[source](db, rec)
                db.flush()
        except (LookupError, ValueError) as exc:
            _quarantine(db, source, key, item["raw"], "apply_error", [{"message": str(exc)[:200]}])
            stats["quarantined"] += 1
            continue
        stats["valid"] += 1
        stats[outcome] += 1
        if prev is None:
            db.add(IngestedRecord(source=source, natural_key=key, content_hash=digest, contract_version=spec.version))
        else:
            prev.content_hash, prev.last_seen_at, prev.last_changed_at = digest, _now(), _now()
    return stats


def demo_catalogue_records() -> list[dict]:
    """The demo seed catalogue expressed as contract records (the scheduled demo source)."""
    from app.seed import SOURCE_NOTE
    from app.seed_data import IMG, ITEMS

    out = []
    for (rslug, name, cuisine, category, price, img, diet, diet_tags, flavours, spice, prep, slots, rating, desc, nut,
         ingredients, allergens) in ITEMS:
        cal, protein, carbs, fat, fibre = nut
        out.append({
            "restaurant_slug": rslug, "name": name, "description": desc, "cuisine": cuisine, "category": category,
            "price": price, "image_url": IMG[img], "diet": diet, "diet_tags": diet_tags, "flavour_tags": flavours,
            "spice_level": spice, "prep_minutes": prep, "meal_slots": slots, "rating": rating,
            "nutrition": {"calories": cal, "protein_g": protein, "carbs_g": carbs, "fat_g": fat, "fibre_g": fibre,
                          "ingredients": ingredients, "allergens": allergens, "source_type": "estimate", "source_note": SOURCE_NOTE},
        })
    return out


def reprocess_quarantine(db: Session, source: str) -> dict:
    """Re-run open quarantined records for a source (after a contract fix or an accepted schema change)."""
    from app.models import QuarantinedRecord

    rows = list(db.scalars(select(QuarantinedRecord).where(QuarantinedRecord.source == source, QuarantinedRecord.status == "open")))
    if not rows:
        return {"reprocessed": 0}
    for r in rows:
        r.status, r.resolved_at = "reprocessed", _now()
    db.flush()
    stats = ingest(db, source, [r.raw for r in rows])
    return {"reprocessed": len(rows), **stats}
