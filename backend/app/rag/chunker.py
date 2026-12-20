"""Load knowledge documents (Markdown with front matter, plain text, PDF) and chunk them."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_CHARS = 900
WINDOW = 700
OVERLAP = 120


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    category: str  # vet | schemes | other
    title: str
    topic: str
    section: str
    text: str
    keywords: str
    source: str
    path: str

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def index_text(self) -> str:
        """Text used for indexing: title + section + keywords + body."""
        return f"{self.title}. {self.section}. {self.keywords}. {self.text}"


def parse_front_matter(raw: str) -> tuple[dict, str]:
    meta: dict[str, str] = {}
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        if end != -1:
            for line in raw[3:end].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            raw = raw[end + 4:]
    return meta, raw.strip()


def _windows(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    pieces = re.split(r"(?<=[.!?\n])\s+", text)
    out, cur = [], ""
    for p in pieces:
        if len(cur) + len(p) + 1 > WINDOW and cur:
            out.append(cur.strip())
            cur = cur[-OVERLAP:] + " " + p
        else:
            cur = f"{cur} {p}" if cur else p
    if cur.strip():
        out.append(cur.strip())
    return out


def chunk_markdown(path: Path, category: str) -> list[Chunk]:
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
    doc_id = path.stem
    title = meta.get("title") or doc_id.replace("_", " ").title()
    chunks: list[Chunk] = []
    sections = re.split(r"\n(?=## )", body)
    for sec in sections:
        lines = sec.strip().splitlines()
        if not lines:
            continue
        if lines[0].startswith("# ") and not lines[0].startswith("## "):
            lines = lines[1:]
            if not lines:
                continue
        heading = lines[0][3:].strip() if lines[0].startswith("## ") else "Overview"
        content = "\n".join(lines[1:] if lines[0].startswith("## ") else lines).strip()
        if not content:
            continue
        for i, w in enumerate(_windows(content)):
            cid = f"{category}/{doc_id}#{_slug(heading)}" + (f"-{i}" if i else "")
            chunks.append(Chunk(cid, doc_id, category, title, meta.get("topic", doc_id), heading, w,
                                meta.get("keywords", ""), meta.get("source", ""), str(path)))
    return chunks


def chunk_plain(path: Path, category: str, text: str) -> list[Chunk]:
    doc_id = path.stem
    title = doc_id.replace("_", " ").title()
    return [Chunk(f"{category}/{doc_id}#part-{i}", doc_id, category, title, doc_id, f"Part {i + 1}", w, "",
                  f"Ingested file: {path.name}", str(path)) for i, w in enumerate(_windows(text))]


def load_pdf_text(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_corpus(knowledge_dir: str | Path) -> list[Chunk]:
    root = Path(knowledge_dir)
    chunks: list[Chunk] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        category = path.parent.name if path.parent != root else "other"
        suffix = path.suffix.lower()
        if suffix == ".md":
            chunks.extend(chunk_markdown(path, category))
        elif suffix == ".txt":
            chunks.extend(chunk_plain(path, category, path.read_text(encoding="utf-8", errors="ignore")))
        elif suffix == ".pdf":
            chunks.extend(chunk_plain(path, category, load_pdf_text(path)))
    return chunks


def corpus_fingerprint(knowledge_dir: str | Path) -> str:
    h = hashlib.sha256()
    for path in sorted(Path(knowledge_dir).rglob("*")):
        if path.is_file():
            h.update(str(path.relative_to(knowledge_dir)).encode())
            h.update(path.read_bytes())
    return h.hexdigest()[:16]
