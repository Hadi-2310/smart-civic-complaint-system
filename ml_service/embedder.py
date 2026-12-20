"""Lightweight local ONNX sentence-embedding transformer for scikit-learn pipelines."""
from typing import List, Optional

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

try:
    from fastembed import TextEmbedding
except Exception:  # pragma: no cover
    TextEmbedding = None

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

_SHARED_EMBEDDER = None
_SHARED_MODEL_NAME: Optional[str] = None


def get_embedding_model(model_name: str = DEFAULT_EMBEDDING_MODEL):
    """Lazily load and reuse the local ONNX sentence-embedding model."""
    global _SHARED_EMBEDDER, _SHARED_MODEL_NAME
    if TextEmbedding is None:
        return None
    if _SHARED_EMBEDDER is None or _SHARED_MODEL_NAME != model_name:
        _SHARED_EMBEDDER = TextEmbedding(model_name=model_name)
        _SHARED_MODEL_NAME = model_name
    return _SHARED_EMBEDDER


class SemanticEmbedder(BaseEstimator, TransformerMixin):
    """
    Scikit-learn compatible dense sentence-embedding transformer using fastembed (ONNX CPU).
    """

    def __init__(self, model_name: str = DEFAULT_EMBEDDING_MODEL):
        self.model_name = model_name

    def fit(self, X, y=None):
        return self

    def transform(self, X) -> np.ndarray:
        texts: List[str] = [str(t or "").strip() for t in X]
        model = get_embedding_model(self.model_name)
        if model is None:
            return np.zeros((len(texts), 384), dtype=np.float32)

        vectors = np.array(list(model.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        return vectors / norms
