"""Munchi's knowledge base: verified documents about the FoodVerse website itself.

The Markdown files in app/munchi/knowledge/ describe features, navigation and architecture. They
were written from the source code and are indexed into the same RAG tables as everything else
(category "site", trust "verified"), so Munchi's specialists retrieve passages with the existing
hybrid search instead of carrying the whole website in a prompt. Normal FoodVerse searches skip
category "site"; Munchi asks for it by name.
"""

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.munchi import MunchiSetting
from app.models.rag import KnowledgeDocument
from app.rag.ingest import upsert_document
from app.rag.loaders import load
from app.rag.retrieval import search

DOCS = Path(__file__).parent / "knowledge"
CATEGORY = "site"

# Which document explains each page (used when a student asks about "this page").
PAGE_DOCS: dict[str, str] = {
    "/": "c1_home_the_demo_clock_and_sign_in",
    "/discover": "c2_24_7_discover_and_the_availability_engin",
    "/crave-ai": "b4_the_recommendation_engine_crave_ai",
    "/crave-ai/agents": "b1_agentic_ai_8_agents_and_an_orchestrator",
    "/food-dna": "c3_food_dna",
    "/pocket": "c4_pocket_budgets",
    "/nutrilens": "c5_nutrilens",
    "/last-call": "c6_last_call_and_experiences",
    "/experiences": "c6_last_call_and_experiences",
    "/orders": "c8_plans_profile_and_the_admin_dashboard",
    "/profile": "c8_plans_profile_and_the_admin_dashboard",
    "/admin/intelligence": "c8_plans_profile_and_the_admin_dashboard",
}

PAGE_NAMES: dict[str, str] = {
    "/": "Home", "/discover": "24/7 Discover", "/crave-ai": "Crave AI", "/crave-ai/agents": "the agent workspace",
    "/food-dna": "Food DNA", "/pocket": "Pocket", "/nutrilens": "NutriLens", "/last-call": "Last Call",
    "/experiences": "Experiences", "/orders": "Plans & saved", "/profile": "Profile",
    "/admin/intelligence": "the Intelligence dashboard",
}


@dataclass
class Source:
    ref: int
    title: str
    heading: str
    content: str
    doc_key: str


def page_key(path: str | None) -> str | None:
    """Normalise a page path to a known page ("/experiences/movie-night" -> "/experiences")."""
    if not path:
        return None
    path = path.split("?")[0].rstrip("/") or "/"
    if path in PAGE_NAMES:
        return path
    for p in sorted(PAGE_NAMES, key=len, reverse=True):
        if p != "/" and path.startswith(p + "/"):
            return p
    return None


def sync_site(db: Session) -> dict:
    stats = {"created": 0, "updated": 0, "unchanged": 0}
    for path in sorted(DOCS.glob("*.md")):
        sections = load(path.read_bytes(), "md")
        title = next((s.heading for s in sections if s.heading), path.stem)
        _, outcome = upsert_document(db, source_key=f"site:{path.stem}", title=title, source_type="md", sections=sections,
                                     category=CATEGORY, trust="verified", meta={"file": path.name})
        stats[outcome] += 1
    return stats


FINGERPRINT_KEY = "site_docs"


def fingerprint() -> str:
    """A hash of every site document, so a deploy that edits them is noticed."""
    h = hashlib.sha256()
    for path in sorted(DOCS.glob("*.md")):
        h.update(path.name.encode())
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def ensure_synced(db: Session) -> None:
    """Index the site documents when Munchi first needs them, and again after a deploy changes them."""
    current = fingerprint()
    setting = db.get(MunchiSetting, FINGERPRINT_KEY)
    have = db.scalar(select(func.count()).select_from(KnowledgeDocument).where(
        KnowledgeDocument.category == CATEGORY, KnowledgeDocument.status == "indexed")) or 0
    if setting is not None and setting.value.get("hash") == current and have >= len(list(DOCS.glob("*.md"))):
        return
    sync_site(db)
    if setting is None:
        db.add(MunchiSetting(key=FINGERPRINT_KEY, value={"hash": current}))
    else:
        setting.value = {"hash": current}
    db.commit()


def retrieve(db: Session, query: str, user_id: uuid.UUID, k: int = 4) -> list[Source]:
    hits, _ = search(db, query, user_id, k=k, category=CATEGORY)
    return [Source(0, h.title, h.heading, h.content, "") for h in hits]


def document(db: Session, stem: str, max_chars: int = 2400) -> Source | None:
    """A whole site document by file stem (for page explanations), trimmed to a size the model can use."""
    from app.models.rag import KnowledgeChunk

    doc = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_key == f"site:{stem}"))
    if doc is None:
        return None
    chunks = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id).order_by(KnowledgeChunk.ord)).all()
    text = "\n".join(c.content for c in chunks)
    return Source(0, doc.title, "", text[:max_chars], stem)


def read_file(stem: str) -> str:
    """Raw text of a knowledge file (used for the tour, which must work without a database round-trip)."""
    p = DOCS / f"{stem}.md"
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def page_paragraph(path: str) -> str:
    """The site-map paragraph describing one page, e.g. the '24/7 Discover (/discover): ...' line."""
    text = read_file("m2_site_map_and_navigation")
    m = re.search(rf"^[^\n]*\(\s*{re.escape(path)}\s*\)[^\n]*$", text, re.MULTILINE)
    return m.group(0).strip() if m else ""
