"""Vector stores: ChromaDB (persistent) or a NumPy matrix fallback."""

from __future__ import annotations

import contextlib
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)
COLLECTION = "dairy-knowledge"


class NumpyStore:
    name = "numpy"

    def __init__(self, path: Path):
        self.path = path
        self.ids: list[str] = []
        self.matrix: np.ndarray | None = None

    def build(self, ids: list[str], vectors: np.ndarray, documents: list[str], metadatas: list[dict]) -> None:
        self.ids, self.matrix = list(ids), vectors.astype(np.float32)
        np.save(self.path / "vectors.npy", self.matrix)
        (self.path / "vector_ids.json").write_text(json.dumps(self.ids))

    def load(self) -> bool:
        vp, ip = self.path / "vectors.npy", self.path / "vector_ids.json"
        if not (vp.exists() and ip.exists()):
            return False
        self.matrix, self.ids = np.load(vp), json.loads(ip.read_text())
        return True

    def query(self, vector: np.ndarray, k: int) -> list[tuple[str, float]]:
        assert self.matrix is not None
        sims = self.matrix @ vector.astype(np.float32)
        order = np.argsort(-sims)[:k]
        return [(self.ids[i], float(sims[i])) for i in order]


class ChromaStore:
    name = "chroma"

    def __init__(self, path: Path):
        import chromadb
        from chromadb.config import Settings

        self.client = chromadb.PersistentClient(path=str(path / "chroma"), settings=Settings(anonymized_telemetry=False))
        self.col: Any = None

    def build(self, ids: list[str], vectors: np.ndarray, documents: list[str], metadatas: list[dict]) -> None:
        with contextlib.suppress(Exception):  # the collection may not exist yet
            self.client.delete_collection(COLLECTION)
        self.col = self.client.get_or_create_collection(name=COLLECTION, embedding_function=None,
                                                        metadata={"hnsw:space": "cosine"})
        clean_meta = [{k: (v if isinstance(v, (str, int, float, bool)) else str(v)) for k, v in m.items()} for m in metadatas]
        self.col.add(ids=ids, embeddings=vectors.tolist(), documents=documents, metadatas=clean_meta)

    def load(self) -> bool:
        try:
            self.col = self.client.get_collection(COLLECTION)
            return self.col.count() > 0
        except Exception:  # noqa: BLE001
            return False

    def query(self, vector: np.ndarray, k: int) -> list[tuple[str, float]]:
        assert self.col is not None
        res = self.col.query(query_embeddings=[vector.tolist()], n_results=min(k, self.col.count()))
        return [(i, 1.0 - float(d)) for i, d in zip(res["ids"][0], res["distances"][0], strict=True)]


def make_store(kind: str, path: Path) -> NumpyStore | ChromaStore:
    path.mkdir(parents=True, exist_ok=True)
    if kind in ("auto", "chroma"):
        try:
            return ChromaStore(path)
        except Exception as exc:  # noqa: BLE001
            log.warning("ChromaDB unavailable (%s); using NumPy store", exc)
    return NumpyStore(path)
