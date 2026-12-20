"""Hybrid retrieval: dense (LSA/transformer) + BM25, fused with reciprocal-rank fusion, then re-ranked.

Queries in Hinglish/Hindi are expanded with an English glossary so they meet the English
guideline text ("thanon mein sujan" -> "udder swelling mastitis").
"""

from __future__ import annotations

import json
import logging
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.agent import lexicon as L
from app.config import get_settings
from app.rag.chunker import Chunk, corpus_fingerprint, load_corpus
from app.rag.embeddings import LSAEmbedder, make_embedder
from app.rag.store import make_store

log = logging.getLogger(__name__)
TOKEN_RX = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)
STOP = {"a", "an", "the", "of", "to", "in", "on", "for", "and", "or", "is", "are", "be", "with", "by", "at", "it", "its", "as", "from", "this", "that", "these", "those", "you", "your", "was", "were", "will", "can", "not", "no", "do", "does", "did", "has", "have", "had", "than", "then", "so", "if", "into", "out", "up", "down", "over", "under", "about", "also", "hai", "hain", "ka", "ki", "ke", "ko", "se", "me", "mein", "par", "pe", "aur", "ya", "bhi", "kya", "na", "ne", "kar", "karna", "raha", "rahi", "rahe", "tha", "thi", "ho", "है", "हैं", "का", "की", "के", "को", "से", "में", "पर", "और", "या", "भी", "क्या", "तो", "ना", "ने"}

GLOSSARY = {
    "thanela": "mastitis udder", "thanon": "udder teat", "than": "udder teat", "sujan": "swelling", "soojan": "swelling",
    "chhichhde": "clots milk", "khoon": "blood", "bukhar": "fever", "chara": "fodder feed eating", "kha": "eating",
    "afara": "bloat", "pet": "belly rumen", "phool": "swollen bloat", "saans": "breathing", "galghotu": "haemorrhagic septicaemia throat",
    "gala": "throat", "gale": "throat", "khurpaka": "foot and mouth disease FMD", "munhpaka": "foot and mouth disease FMD",
    "khur": "hoof foot", "chhale": "blisters", "laar": "saliva drooling", "lumpy": "lumpy skin disease LSD", "gaanth": "lumps nodules skin",
    "gaanthein": "lumps nodules skin", "byane": "calving", "byayi": "calving", "jer": "placenta retained", "dast": "diarrhoea",
    "gobar": "dung", "bachhda": "calf", "bachhde": "calf", "kilni": "ticks", "chichdi": "ticks", "garmi": "heat",
    "loo": "heat stress", "zeher": "poisoning", "zehar": "poisoning", "zehreela": "poisoning toxic", "zahreela": "poisoning toxic", "ghaav": "wound", "chot": "injury wound", "khansi": "cough", "naak": "nasal",
    "tika": "vaccination vaccine", "teeka": "vaccination vaccine", "yojana": "scheme", "bima": "insurance", "beema": "insurance",
    "loan": "loan credit KCC", "karz": "loan credit", "subsidy": "subsidy", "anudan": "subsidy", "uth": "stand down",
    "gaabhin": "pregnant pregnancy", "garbh": "pregnancy conception", "lungdi": "black quarter BQ", "muft": "free",
    "doodh": "milk", "kam": "drop reduced", "kamzor": "weak", "tag": "ear tag", "helpline": "1962 helpline",
    "बुखार": "fever", "थनैला": "mastitis", "सूजन": "swelling", "दूध": "milk", "दस्त": "diarrhoea", "अफारा": "bloat",
    "गलघोटू": "haemorrhagic septicaemia", "खुरपका": "foot and mouth disease", "लम्पी": "lumpy skin disease", "टीका": "vaccination",
    "योजना": "scheme", "बीमा": "insurance", "लोन": "loan", "किलनी": "ticks", "जेर": "placenta", "गर्मी": "heat",
}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RX.findall(text.lower()) if t not in STOP and len(t) > 1]


def expand_query(q: str) -> str:
    extra = [GLOSSARY[t] for t in tokenize(q) if t in GLOSSARY]
    for code, rx in L.COMPILED_SYMPTOMS.items():
        if rx.search(q):
            extra.append(L.SYMPTOMS[code]["en"])
    return q + " " + " ".join(extra)


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = docs
        self.avgdl = sum(len(d) for d in docs) / max(len(docs), 1)
        df: Counter = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, q: list[str]) -> list[float]:
        out = []
        for d, tf in zip(self.docs, self.tf, strict=True):
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avgdl))
            out.append(s)
        return out


@dataclass
class Hit:
    chunk: Chunk
    score: float
    dense: float
    lexical: float

    def to_dict(self) -> dict:
        c = self.chunk
        return {"chunk_id": c.chunk_id, "title": c.title, "section": c.section, "category": c.category, "topic": c.topic,
                "text": c.text, "source": c.source, "score": round(self.score, 4), "dense": round(self.dense, 4),
                "lexical": round(self.lexical, 4)}


class Retriever:
    def __init__(self, knowledge_dir: str, index_dir: str, store_kind: str, embed_backend: str, model_name: str):
        self.knowledge_dir, self.index_dir = Path(knowledge_dir), Path(index_dir)
        self.store_kind, self.embed_backend, self.model_name = store_kind, embed_backend, model_name
        self.chunks: list[Chunk] = []
        self.by_id: dict[str, Chunk] = {}
        self.embedder: Any = None
        self.store: Any = None
        self.bm25: BM25 | None = None
        self.info: dict = {}

    # ---------------------------------------------------------------- build / load
    def ensure(self) -> Retriever:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        fp = corpus_fingerprint(self.knowledge_dir)
        meta_path = self.index_dir / "index_meta.json"
        self.chunks = load_corpus(self.knowledge_dir)
        self.by_id = {c.chunk_id: c for c in self.chunks}
        self.bm25 = BM25([tokenize(c.index_text) for c in self.chunks])
        meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        self.store = make_store(self.store_kind, self.index_dir)
        emb_path = self.index_dir / "embedder.joblib"
        fresh = meta.get("fingerprint") == fp and meta.get("store") == self.store.name
        if fresh and meta.get("embedder") == "lsa" and emb_path.exists() and self.store.load():
            self.embedder = LSAEmbedder.load(emb_path)
        elif fresh and meta.get("embedder") == "sentence-transformers" and self.store.load():
            self.embedder = make_embedder("sentence-transformers", self.model_name)
        else:
            self.build(fp)
        self.info = {"chunks": len(self.chunks), "documents": len({c.doc_id for c in self.chunks}),
                     "store": self.store.name, "embedder": getattr(self.embedder, "name", "?"), "fingerprint": fp}
        return self

    def build(self, fp: str) -> None:
        texts = [c.index_text for c in self.chunks]
        self.embedder = make_embedder(self.embed_backend, self.model_name).fit(texts)
        vectors = self.embedder.encode(texts)
        self.store.build([c.chunk_id for c in self.chunks], vectors, [c.text for c in self.chunks],
                         [{"title": c.title, "section": c.section, "category": c.category, "topic": c.topic} for c in self.chunks])
        if isinstance(self.embedder, LSAEmbedder):
            self.embedder.save(self.index_dir / "embedder.joblib")
        (self.index_dir / "index_meta.json").write_text(json.dumps(
            {"fingerprint": fp, "store": self.store.name, "embedder": self.embedder.name, "chunks": len(self.chunks)}))
        log.info("Built knowledge index: %d chunks (%s, %s)", len(self.chunks), self.store.name, self.embedder.name)

    # ---------------------------------------------------------------- search
    def search(self, query: str, k: int = 4, category: str | None = None, purpose: str | None = None) -> list[Hit]:
        if not self.chunks:
            return []
        q = expand_query(query)
        q_tokens = tokenize(q)
        pool = 30
        if self.bm25 is None or self.store is None or self.embedder is None:
            raise RuntimeError("retriever not initialised: call ensure() first")
        dense = self.store.query(self.embedder.encode([q])[0], pool)
        lex_scores = self.bm25.scores(q_tokens)
        lex_rank = sorted(range(len(self.chunks)), key=lambda i: -lex_scores[i])[:pool]
        rrf: dict[str, float] = {}
        dense_map = dict(dense)
        for rank, (cid, _) in enumerate(dense):
            rrf[cid] = rrf.get(cid, 0) + 1 / (60 + rank)
        lex_map = {}
        for rank, i in enumerate(lex_rank):
            cid = self.chunks[i].chunk_id
            lex_map[cid] = lex_scores[i]
            if lex_scores[i] > 0:
                rrf[cid] = rrf.get(cid, 0) + 1 / (60 + rank)
        qset = set(q_tokens)
        hits = []
        for cid, base in rrf.items():
            c = self.by_id.get(cid)
            if c is None or (category and c.category != category):
                continue
            ctoks = set(tokenize(c.index_text))
            coverage = len(qset & ctoks) / max(len(qset), 1)
            title_hit = len(qset & set(tokenize(c.title + " " + c.keywords))) / max(len(qset), 1)
            score = base * 30 + 0.6 * coverage + 0.4 * title_hit + 0.2 * max(dense_map.get(cid, 0), 0)
            if purpose == "first_aid" and c.section.lower().startswith("safe first steps"):
                score += 0.35
            if purpose == "urgency" and c.section.lower() in ("urgency", "when to call the vet / 1962"):
                score += 0.2
            hits.append(Hit(c, score, dense_map.get(cid, 0.0), lex_map.get(cid, 0.0)))
        hits.sort(key=lambda h: -h.score)
        return hits[:k]

    def section(self, doc_id: str, heading_prefix: str) -> Chunk | None:
        return next((c for c in self.chunks if c.doc_id == doc_id and c.section.lower().startswith(heading_prefix.lower())), None)

    def first_aid(self, query: str) -> tuple[list[str], list[Hit]]:
        """Return bullet steps from the best matching guide's 'Safe first steps' section."""
        hits = self.search(query, k=4, category="vet", purpose="first_aid")
        if not hits:
            return [], []
        doc_id = hits[0].chunk.doc_id
        sec = self.section(doc_id, "Safe first steps")
        steps = [ln.lstrip("- ").strip() for ln in (sec.text.splitlines() if sec else []) if ln.strip().startswith("-")]
        return steps, ([Hit(sec, hits[0].score, hits[0].dense, hits[0].lexical)] if sec else []) + hits[:2]


_retriever: Retriever | None = None
_lock = threading.Lock()


def get_retriever() -> Retriever:
    global _retriever
    with _lock:
        if _retriever is None:
            s = get_settings()
            _retriever = Retriever(s.knowledge_dir, s.rag_index_dir, s.vector_store, s.embedding_backend, s.sentence_model).ensure()
        return _retriever


def reset_retriever() -> None:
    global _retriever
    with _lock:
        _retriever = None
