"""Local semantic topic extraction powered by sentence-transformers/all-MiniLM-L6-v2."""

from __future__ import annotations

import os
import threading
import time
from typing import Sequence

from logger import app_logger
from schemas import CandidateTopic, ValueTagMatch

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_THRESHOLD = 0.35

_model_lock = threading.Lock()
_model_instance = None


def get_similarity_threshold() -> float:
    """Return the configured cosine similarity threshold for semantic value tagging."""
    raw = os.getenv("SIMILARITY_THRESHOLD", str(DEFAULT_THRESHOLD)).strip()
    try:
        value = float(raw)
        return max(0.0, min(1.0, value))
    except ValueError:
        return DEFAULT_THRESHOLD


def get_embedding_model():
    """Load and cache the all-MiniLM-L6-v2 model locally (offline-first)."""
    global _model_instance
    if _model_instance is not None:
        return _model_instance

    with _model_lock:
        if _model_instance is not None:
            return _model_instance

        from sentence_transformers import SentenceTransformer

        started = time.perf_counter()
        try:
            _model_instance = SentenceTransformer(MODEL_NAME, local_files_only=True)
        except Exception:
            if os.getenv("HF_HUB_OFFLINE", "").strip() == "1":
                raise
            app_logger.warning("Local HF cache miss for %s; attempting download.", MODEL_NAME)
            _model_instance = SentenceTransformer(MODEL_NAME)

        elapsed_ms = (time.perf_counter() - started) * 1000
        app_logger.info("Loaded embedding model %s in %.1f ms", MODEL_NAME, elapsed_ms)
        return _model_instance


def preload_embedding_model() -> float:
    """Warm up the embedding model at startup and return elapsed load time in ms."""
    started = time.perf_counter()
    get_embedding_model()
    return (time.perf_counter() - started) * 1000


def extract_value_tags(
    text: str,
    candidate_topics: Sequence[CandidateTopic],
    threshold: float | None = None,
    top_k: int = 3,
    field_name: str = "",
) -> list[ValueTagMatch]:
    """Match free-text input against candidate topics via normalized cosine similarity."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) < 2 or not candidate_topics:
        return []

    cutoff = get_similarity_threshold() if threshold is None else threshold
    started = time.perf_counter()

    model = get_embedding_model()
    topic_texts = [
        f"{t.tag.replace('_', ' ')}: {t.description}".strip(": ")
        for t in candidate_topics
    ]

    query_vec = model.encode([cleaned], normalize_embeddings=True)[0]
    topic_vecs = model.encode(topic_texts, normalize_embeddings=True)
    scores = topic_vecs @ query_vec

    ranked = sorted(
        (
            (candidate_topics[i].tag, max(0.0, min(1.0, float(scores[i]))))
            for i in range(len(candidate_topics))
        ),
        key=lambda item: item[1],
        reverse=True,
    )

    matches = [
        ValueTagMatch(tag=tag, score=round(score, 4))
        for tag, score in ranked
        if score >= cutoff
    ][:top_k]

    elapsed_ms = (time.perf_counter() - started) * 1000
    preview = cleaned[:80] + ("..." if len(cleaned) > 80 else "")
    top_summary = [(tag, round(score, 4)) for tag, score in ranked[:3]]
    app_logger.info(
        "SEMANTIC_TAG field=%s threshold=%.2f matched=%s top3=%s elapsed_ms=%.1f input=%r",
        field_name or "unknown",
        cutoff,
        [(m.tag, m.score) for m in matches],
        top_summary,
        elapsed_ms,
        preview,
    )
    return matches
