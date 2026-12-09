"""Split sections into overlapping chunks on paragraph/sentence boundaries.

Target ~CHUNK_CHARS characters (about 150-200 tokens), with OVERLAP characters carried over
so a fact split across a boundary is still retrievable. Each chunk keeps its section heading.
"""

import re
from dataclasses import dataclass

from app.rag.loaders import Section

CHUNK_CHARS = 800
OVERLAP = 120
_SENT = re.compile(r"(?<=[.!?])\s+")


@dataclass
class Chunk:
    ord: int
    heading: str
    content: str
    tokens: int


def approx_tokens(text: str) -> int:
    return max(1, round(len(text) / 4))


def _units(text: str) -> list[str]:
    out = []
    for para in re.split(r"\n\s*\n", text.strip()):
        para = re.sub(r"[ \t]+", " ", para).strip()
        if not para:
            continue
        if len(para) <= CHUNK_CHARS:
            out.append(para)
        else:
            out += [s for s in _SENT.split(para) if s]
    return out


def chunk_sections(sections: list[Section]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in sections:
        buf = ""
        for unit in _units(sec.text):
            while len(unit) > CHUNK_CHARS:  # a single very long sentence
                chunks.append(Chunk(len(chunks), sec.heading, unit[:CHUNK_CHARS], 0))
                unit = unit[CHUNK_CHARS - OVERLAP:]
            if buf and len(buf) + len(unit) + 1 > CHUNK_CHARS:
                chunks.append(Chunk(len(chunks), sec.heading, buf, 0))
                tail = buf[-OVERLAP:]
                buf = tail[tail.find(" ") + 1:] if " " in tail else ""
            buf = f"{buf}\n{unit}".strip() if buf else unit
        if buf:
            chunks.append(Chunk(len(chunks), sec.heading, buf, 0))
    for c in chunks:
        c.tokens = approx_tokens(c.content)
    return chunks
