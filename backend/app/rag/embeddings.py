"""Text embeddings.

* ``LSAEmbedder`` (default, offline): TF-IDF over word 1-2-grams and character 2-4-grams,
  reduced with TruncatedSVD (latent semantic analysis) and L2-normalised. Character n-grams
  make it robust to Hinglish spelling variation ("sujan" / "soojan").
* ``SentenceTransformerEmbedder``: multilingual transformer, used automatically when the
  package and model are available (e.g. on a machine that can reach Hugging Face).
"""

from __future__ import annotations

import logging
from pathlib import Path

import joblib
import numpy as np
from scipy.sparse import hstack
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

log = logging.getLogger(__name__)


class LSAEmbedder:
    name = "lsa"

    def __init__(self, dims: int = 192):
        self.dims = dims
        self.word = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, min_df=1,
                                    token_pattern=r"(?u)[\wऀ-ॿ]+")  # noqa: S106 - a regex, not a password
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, min_df=1)
        self.svd: TruncatedSVD | None = None

    def fit(self, texts: list[str]) -> LSAEmbedder:
        texts = [t.lower() for t in texts]
        x = hstack([self.word.fit_transform(texts), self.char.fit_transform(texts)]).tocsr()
        n = max(2, min(self.dims, x.shape[0] - 1, x.shape[1] - 1))
        self.svd = TruncatedSVD(n_components=n, random_state=42).fit(x)
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        assert self.svd is not None, "embedder not fitted"
        texts = [t.lower() for t in texts]
        x = hstack([self.word.transform(texts), self.char.transform(texts)]).tocsr()
        return normalize(self.svd.transform(x)).astype(np.float32)

    def save(self, path: Path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> LSAEmbedder:
        return joblib.load(path)


class SentenceTransformerEmbedder:
    name = "sentence-transformers"

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer  # optional dependency

        self.model = SentenceTransformer(model_name)

    def fit(self, texts: list[str]) -> SentenceTransformerEmbedder:
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True), dtype=np.float32)


def make_embedder(backend: str, model_name: str) -> LSAEmbedder | SentenceTransformerEmbedder:
    if backend in ("auto", "sentence-transformers"):
        try:
            return SentenceTransformerEmbedder(model_name)
        except Exception as exc:  # noqa: BLE001 - any import/download failure means fall back
            if backend == "sentence-transformers":
                log.warning("sentence-transformers unavailable (%s); falling back to LSA", exc)
            else:
                log.info("Using LSA embeddings (sentence-transformers unavailable: %s)", type(exc).__name__)
    return LSAEmbedder()
