"""
Stage 2: Bi-Encoder Semantic Retrieval.

Uses sentence-transformers (all-MiniLM-L6-v2) to:
1. Encode JD → query vector (384D)
2. Encode all candidate profiles → vectors (pre-computed where possible)
3. Compute cosine similarity via FAISS ANN search
4. Return top-K most semantically similar candidates

Why bi-encoder over TF-IDF baseline:
- Understands semantic equivalences: "risk management" ≈ "risk assessment"
- Domain-agnostic sentence understanding
- Pre-computable candidate vectors → sub-100ms retrieval for 100K+ candidates

Limitations (why we need cross-encoder in Stage 3):
- Cannot capture fine-grained JD-profile interactions
- ~5-10 nDCG points lower than cross-encoder for reranking
"""

from __future__ import annotations
import numpy as np
from typing import Optional
from loguru import logger

try:
    from sentence_transformers import SentenceTransformer
    import faiss
    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False
    logger.warning("sentence-transformers or faiss not installed; using cosine fallback")

from scraper.extractors.data_models import LinkedInProfile
from matcher.models.data_models import JobDescription, MatchResult
from matcher.normalizer.profile_normalizer import ProfileNormalizer


MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DIM = 384  # paraphrase-multilingual-MiniLM-L12-v2 outputs 384D


def cosine_similarity_numpy(a: np.ndarray, b: np.ndarray) -> float:
    """Fallback cosine similarity when FAISS is not available."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


class BiEncoder:
    """
    Sentence-BERT bi-encoder with FAISS ANN index for fast retrieval.

    In mock/testing mode (no GPU, no model downloaded), uses random
    embeddings to simulate the retrieval stage behavior.
    """

    def __init__(self, model_name: str = MODEL_NAME, mock_mode: bool = False):
        self.model_name = model_name
        self.mock_mode = mock_mode
        self._model: Optional[object] = None
        self._normalizer = ProfileNormalizer()
        self._index: Optional[object] = None  # FAISS index
        self._indexed_profiles: list[LinkedInProfile] = []

        if not mock_mode and HAS_DEPS:
            logger.info(f"Loading bi-encoder model: {model_name}")
            self._model = SentenceTransformer(model_name)
            logger.info("Bi-encoder model loaded")

    def _encode(self, text: str) -> np.ndarray:
        if self.mock_mode or not HAS_DEPS or self._model is None:
            # Deterministic mock embedding based on text hash
            np.random.seed(hash(text[:100]) % (2**31))
            vec = np.random.randn(EMBEDDING_DIM).astype(np.float32)
            return vec / np.linalg.norm(vec)

        embedding = self._model.encode(text, convert_to_numpy=True, normalize_embeddings=True)
        return embedding.astype(np.float32)

    def encode_jd(self, jd: JobDescription) -> np.ndarray:
        """Compact JD query: title + required skills + min years (~40 tokens)."""
        skills = ", ".join(jd.hard_criteria.required_skills[:8]) if jd.hard_criteria.required_skills else ""
        yoe = f"{jd.hard_criteria.min_years_experience:.0f}+ years exp" if jd.hard_criteria.min_years_experience else ""
        parts = [jd.title]
        if skills:
            parts.append(f"Skills: {skills}")
        if yoe:
            parts.append(yoe)
        return self._encode(" | ".join(parts))

    def encode_profile(self, profile: LinkedInProfile) -> np.ndarray:
        """Compact profile: title, company, skills, edu (~60 tokens)."""
        return self._encode(self._normalizer.compact_text(profile))

    def build_index(self, profiles: list[LinkedInProfile]):
        """Pre-compute and index all candidate embeddings."""
        self._indexed_profiles = profiles
        embeddings = np.vstack([self.encode_profile(p) for p in profiles])

        if HAS_DEPS and not self.mock_mode:
            self._index = faiss.IndexFlatIP(EMBEDDING_DIM)  # Inner product = cosine (normalized)
            self._index.add(embeddings)
            logger.info(f"FAISS index built with {len(profiles)} candidates")
        else:
            # Store raw embeddings for numpy fallback
            self._index = embeddings
            logger.info(f"Numpy index built with {len(profiles)} candidates (mock/fallback)")

    def retrieve(
        self,
        jd: JobDescription,
        profiles: list[LinkedInProfile],
        top_k: int = 50,
    ) -> list[tuple[LinkedInProfile, float]]:
        """
        Retrieve top-K most semantically similar candidates.
        Returns list of (profile, similarity_score) sorted by score descending.
        """
        if not profiles:
            return []

        # Build index if needed
        if self._index is None or self._indexed_profiles != profiles:
            self.build_index(profiles)

        query_vec = self.encode_jd(jd)
        top_k = min(top_k, len(profiles))

        if HAS_DEPS and not self.mock_mode and hasattr(self._index, "search"):
            scores, indices = self._index.search(query_vec.reshape(1, -1), top_k)
            results = [
                (self._indexed_profiles[idx], float(scores[0][i]))
                for i, idx in enumerate(indices[0])
                if idx >= 0
            ]
        else:
            # Numpy fallback: compute all cosine similarities
            all_embeddings = self._index if isinstance(self._index, np.ndarray) else np.vstack(
                [self.encode_profile(p) for p in profiles]
            )
            similarities = all_embeddings @ query_vec  # dot product (already normalized)
            top_indices = np.argsort(similarities)[::-1][:top_k]
            results = [
                (self._indexed_profiles[idx], float(similarities[idx]))
                for idx in top_indices
            ]

        logger.info(
            f"Bi-encoder retrieved top-{len(results)} of {len(profiles)} candidates "
            f"(best score: {results[0][1]:.3f})"
        )
        return results

    def create_results(
        self,
        jd: JobDescription,
        ranked_profiles: list[tuple[LinkedInProfile, float]],
    ) -> list[MatchResult]:
        """Convert bi-encoder results to MatchResult objects."""
        return [
            MatchResult(
                profile_id=profile.profile_id,
                job_id=jd.job_id,
                candidate_name=profile.full_name,
                passed_hard_filter=True,
                final_score=round(similarity * 100, 2),
                confidence=similarity,
                stage_reached="bi_encoder",
            )
            for profile, similarity in ranked_profiles
        ]
