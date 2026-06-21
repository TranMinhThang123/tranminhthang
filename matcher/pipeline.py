"""
Job Matching Pipeline Orchestrator.

Coordinates all 4 stages:
  Stage 0: Data normalization (JD parsing + Profile serialization)
  Stage 1: Hard criteria filter (binary pass/fail)
  Stage 2: Bi-encoder retrieval (fast semantic ranking → top-K)
  Stage 3: Cross-encoder reranking (high accuracy scoring → top-20)
  Stage 4: LLM verification + explainability (top-10 only)

Design philosophy: each stage filters/refines the candidate pool so
expensive operations only run on the most promising candidates.
"""

from __future__ import annotations
import time
from dataclasses import dataclass, field
from loguru import logger

from scraper.extractors.data_models import LinkedInProfile
from matcher.models.data_models import JobDescription, MatchResult
from matcher.normalizer.jd_parser import parse_jd
from matcher.normalizer.profile_normalizer import ProfileNormalizer
from matcher.stages.hard_filter import HardFilter
from matcher.stages.bi_encoder import BiEncoder
from matcher.stages.cross_encoder import CrossEncoderReranker
from matcher.stages.llm_verifier import LLMVerifier


@dataclass
class PipelineConfig:
    bi_encoder_top_k: int = 50
    cross_encoder_top_k: int = 20
    llm_top_n: int = 10
    mock_mode: bool = True
    enable_llm: bool = True


@dataclass
class PipelineResult:
    job_id: str
    job_title: str
    total_candidates: int
    hard_filter_passed: int
    bi_encoder_top_k: int
    cross_encoder_top_k: int
    final_shortlist: list[MatchResult] = field(default_factory=list)
    rejected_by_hard_filter: list[MatchResult] = field(default_factory=list)
    latency_ms: float = 0.0

    def summary(self) -> str:
        return (
            f"Pipeline completed for '{self.job_title}'\n"
            f"  Total candidates: {self.total_candidates}\n"
            f"  Passed hard filter: {self.hard_filter_passed} ({self.hard_filter_passed/max(self.total_candidates,1):.0%})\n"
            f"  After bi-encoder: {self.bi_encoder_top_k}\n"
            f"  Final shortlist: {len(self.final_shortlist)}\n"
            f"  Latency: {self.latency_ms:.0f}ms\n"
            f"  Top candidate: {self.final_shortlist[0].candidate_name} "
            f"({self.final_shortlist[0].final_score:.1f}/100)" if self.final_shortlist else ""
        )


class MatchingPipeline:
    """
    4-stage job-candidate matching pipeline for banking recruitment.
    """

    def __init__(self, config: PipelineConfig = None):
        self.config = config or PipelineConfig()
        self._normalizer = ProfileNormalizer()
        self._hard_filter = HardFilter(self._normalizer)
        self._bi_encoder = BiEncoder(mock_mode=self.config.mock_mode)
        self._cross_encoder = CrossEncoderReranker(mock_mode=self.config.mock_mode)
        self._llm_verifier = LLMVerifier(mock_mode=self.config.mock_mode)

    def run(
        self,
        jd: JobDescription,
        profiles: list[LinkedInProfile],
    ) -> PipelineResult:
        """
        Run the full matching pipeline.

        Args:
            jd: Parsed JobDescription with hard criteria
            profiles: Pool of LinkedInProfile candidates

        Returns:
            PipelineResult with ranked shortlist and metadata
        """
        start_time = time.time()
        logger.info(f"Starting matching pipeline for '{jd.title}' with {len(profiles)} candidates")

        # --- STAGE 1: Hard Filter ---
        passed_profiles, rejected_results = self._hard_filter.filter_batch(profiles, jd)

        if not passed_profiles:
            logger.warning("All candidates rejected by hard filter")
            return PipelineResult(
                job_id=jd.job_id,
                job_title=jd.title,
                total_candidates=len(profiles),
                hard_filter_passed=0,
                bi_encoder_top_k=0,
                cross_encoder_top_k=0,
                rejected_by_hard_filter=rejected_results,
                latency_ms=(time.time() - start_time) * 1000,
            )

        # --- STAGE 2: Bi-Encoder Retrieval ---
        top_k = min(self.config.bi_encoder_top_k, len(passed_profiles))
        bi_encoder_results = self._bi_encoder.retrieve(jd, passed_profiles, top_k=top_k)
        top_profiles = [profile for profile, _ in bi_encoder_results]

        # --- STAGE 3: Cross-Encoder Reranking ---
        cross_k = min(self.config.cross_encoder_top_k, len(top_profiles))
        cross_results = self._cross_encoder.rerank(jd, top_profiles, top_k=cross_k)

        # --- STAGE 4: LLM Verification (top-N only) ---
        if self.config.enable_llm and cross_results:
            # Build profile lookup
            profile_map = {p.profile_id: p for p in passed_profiles}
            results_with_profiles = [
                (profile_map[r.profile_id], r)
                for r in cross_results
                if r.profile_id in profile_map
            ]
            final_results = self._llm_verifier.verify_batch(
                results_with_profiles,
                jd,
                top_n=self.config.llm_top_n,
            )
        else:
            final_results = cross_results

        latency_ms = (time.time() - start_time) * 1000
        logger.info(f"Pipeline completed in {latency_ms:.0f}ms")

        result = PipelineResult(
            job_id=jd.job_id,
            job_title=jd.title,
            total_candidates=len(profiles),
            hard_filter_passed=len(passed_profiles),
            bi_encoder_top_k=len(bi_encoder_results),
            cross_encoder_top_k=cross_k,
            final_shortlist=final_results,
            rejected_by_hard_filter=rejected_results,
            latency_ms=latency_ms,
        )
        logger.info(result.summary())
        return result

    @classmethod
    def from_raw_jd(
        cls,
        job_id: str,
        title: str,
        company: str,
        description: str,
        profiles: list[LinkedInProfile],
        config: PipelineConfig = None,
    ) -> "tuple[MatchingPipeline, PipelineResult]":
        """Convenience method: parse JD from raw text and run pipeline."""
        jd = parse_jd(job_id, title, company, description)
        pipeline = cls(config)
        result = pipeline.run(jd, profiles)
        return pipeline, result
