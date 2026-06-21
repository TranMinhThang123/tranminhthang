"""
Composite Credibility Scorer.

Combines signals from all 3 tiers into a single credibility score (0-100)
with a final verdict: HARD_REJECT / SOFT_REJECT / REVIEW / ACCEPT.

Score formula:
  Base score: 100 - temporal_penalties - structural_penalties
  Semantic score (Tier 2): weighted average of 5 semantic checks
  Final: base * 0.4 + semantic * 0.6
  LLM adjustment: applied if available (±15 points)

Thresholds:
  score < 35 → HARD_REJECT (auto-excluded from shortlist)
  35 ≤ score < 55 → SOFT_REJECT (excluded but logged for review)
  55 ≤ score < 75 → REVIEW (passes to matching but flagged for HR)
  score ≥ 75 → ACCEPT (credible, proceeds normally)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from loguru import logger

from scraper.extractors.data_models import LinkedInProfile
from credibility_filter.tier1.temporal_checker import TemporalChecker
from credibility_filter.tier1.hard_excludes import HardExcludeChecker
from credibility_filter.tier2.semantic_validator import SemanticValidator
from credibility_filter.tier3.llm_judge import LLMCredibilityJudge


VERDICT_THRESHOLDS = {
    "HARD_REJECT": 35,
    "SOFT_REJECT": 55,
    "REVIEW": 75,
    "ACCEPT": 100,
}

# Semantic check weights (Tier 2)
SEMANTIC_WEIGHTS = {
    "title_description_alignment": 0.25,
    "skills_experience_alignment": 0.25,
    "endorsement_plausibility": 0.20,
    "buzzword_density": 0.15,
    "banking_domain_substance": 0.15,
}


@dataclass
class CredibilityResult:
    profile_id: str
    candidate_name: str

    # Score breakdown
    base_score: float = 100.0           # After Tier 1 penalties
    semantic_score: float = 100.0       # After Tier 2 checks
    llm_score: Optional[float] = None  # From Tier 3 (if run)
    final_score: float = 0.0

    # Verdict
    verdict: str = "REVIEW"  # HARD_REJECT / SOFT_REJECT / REVIEW / ACCEPT
    auto_rejected: bool = False

    # Flags and explanations
    hard_flags: list[str] = field(default_factory=list)
    temporal_flags: list[str] = field(default_factory=list)
    semantic_flags: dict = field(default_factory=dict)
    llm_assessment: dict = field(default_factory=dict)

    # Overall summary
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "profile_id": self.profile_id,
            "candidate_name": self.candidate_name,
            "final_score": round(self.final_score, 1),
            "verdict": self.verdict,
            "auto_rejected": self.auto_rejected,
            "base_score": round(self.base_score, 1),
            "semantic_score": round(self.semantic_score, 1),
            "llm_score": round(self.llm_score, 1) if self.llm_score else None,
            "hard_flags": self.hard_flags,
            "temporal_flags": self.temporal_flags,
            "semantic_checks": {
                k: {"score": round(v.get("score", 0) * 100, 1), "penalty": v.get("penalty", 0)}
                for k, v in self.semantic_flags.items()
            },
            "llm_assessment": self.llm_assessment,
            "summary": self.summary,
        }


from typing import Optional


class CredibilityScorer:
    """
    Orchestrates the 3-tier credibility filtering pipeline.
    """

    def __init__(
        self,
        mock_mode: bool = True,
        enable_llm: bool = False,  # Off by default to save API costs
    ):
        self.mock_mode = mock_mode
        self.enable_llm = enable_llm
        self._temporal = TemporalChecker()
        self._hard_excludes = HardExcludeChecker()
        self._semantic = SemanticValidator(mock_mode=mock_mode)
        self._llm = LLMCredibilityJudge(mock_mode=mock_mode) if enable_llm else None

    def score(self, profile: LinkedInProfile) -> CredibilityResult:
        """Run full 3-tier credibility assessment."""
        result = CredibilityResult(
            profile_id=profile.profile_id,
            candidate_name=profile.full_name,
        )

        # === TIER 1: Hard Rules ===
        hard_flags = self._hard_excludes.check(profile)
        temporal_flags = self._temporal.check(profile)

        auto_reject_flags = [f for f in hard_flags if f.is_auto_reject]
        if auto_reject_flags:
            result.auto_rejected = True
            result.verdict = "HARD_REJECT"
            result.final_score = 0.0
            result.hard_flags = [f.description for f in auto_reject_flags]
            result.summary = f"Auto-rejected: {auto_reject_flags[0].description}"
            return result

        # Compute base score from penalties (HardExcludeFlag has no penalty; use fixed 10/flag)
        hard_penalty = len(hard_flags) * 10
        tier1_penalty = hard_penalty + sum(f.penalty for f in temporal_flags)
        result.base_score = max(0, 100 - tier1_penalty)
        result.hard_flags = [f.description for f in hard_flags]
        result.temporal_flags = [f.description for f in temporal_flags]

        # === TIER 2: Semantic Validation ===
        semantic_flags = self._semantic.validate(profile)

        semantic_score = 0.0
        semantic_dict = {}

        for flag in semantic_flags:
            weight = SEMANTIC_WEIGHTS.get(flag.check_name, 0.2)
            semantic_score += flag.score * weight
            semantic_dict[flag.check_name] = {
                "score": flag.score,
                "penalty": flag.penalty,
                "description": flag.description,
            }

        # Normalize if weights don't add to 1.0
        total_weight = sum(SEMANTIC_WEIGHTS.get(f.check_name, 0.2) for f in semantic_flags)
        if total_weight > 0:
            semantic_score = semantic_score / total_weight

        result.semantic_score = semantic_score * 100
        result.semantic_flags = semantic_dict

        # Combine Tier 1 + Tier 2
        result.final_score = result.base_score * 0.4 + result.semantic_score * 0.6

        # === TIER 3: LLM Deep Analysis (if enabled) ===
        if self.enable_llm and self._llm and result.final_score >= 35:
            llm_result = self._llm.judge(profile)
            llm_score = llm_result.get("credibility_score", 50)
            result.llm_score = float(llm_score)
            result.llm_assessment = llm_result

            # Blend LLM score (30% weight)
            result.final_score = result.final_score * 0.7 + llm_score * 0.3

        # Determine verdict
        result.verdict = self._get_verdict(result.final_score)
        result.summary = self._build_summary(result, profile)

        logger.debug(
            f"Credibility: {profile.full_name} → {result.final_score:.1f}/100 [{result.verdict}]"
        )
        return result

    def _get_verdict(self, score: float) -> str:
        if score < VERDICT_THRESHOLDS["HARD_REJECT"]:
            return "HARD_REJECT"
        elif score < VERDICT_THRESHOLDS["SOFT_REJECT"]:
            return "SOFT_REJECT"
        elif score < VERDICT_THRESHOLDS["REVIEW"]:
            return "REVIEW"
        return "ACCEPT"

    def _build_summary(self, result: CredibilityResult, profile: LinkedInProfile) -> str:
        parts = [f"Score: {result.final_score:.1f}/100 [{result.verdict}]"]

        if result.temporal_flags:
            parts.append(f"Timeline issues: {len(result.temporal_flags)}")
        if result.hard_flags:
            parts.append(f"Hard flags: {len(result.hard_flags)}")

        # Worst semantic check
        worst = min(
            result.semantic_flags.items(),
            key=lambda kv: kv[1].get("score", 1.0),
            default=None,
        )
        if worst:
            k, v = worst
            if v.get("score", 1.0) < 0.5:
                parts.append(f"Weakest check: {k} ({v['score']:.0%})")

        if result.llm_assessment:
            verdict = result.llm_assessment.get("verdict", "")
            if verdict:
                parts.append(f"LLM verdict: {verdict}")

        return " | ".join(parts)

    def score_batch(
        self,
        profiles: list[LinkedInProfile],
        run_llm_top_n: int = 0,
    ) -> list[CredibilityResult]:
        """
        Score all profiles. If run_llm_top_n > 0, runs LLM on highest-scoring profiles.
        """
        results = []
        for profile in profiles:
            result = self.score(profile)
            results.append(result)

        results.sort(key=lambda r: r.final_score, reverse=True)

        # Run LLM on top-N if requested and LLM judge available
        if run_llm_top_n > 0 and self._llm:
            for result in results[:run_llm_top_n]:
                profile = next(p for p in profiles if p.profile_id == result.profile_id)
                llm_result = self._llm.judge(profile)
                llm_score = float(llm_result.get("credibility_score", 50))
                result.llm_score = llm_score
                result.llm_assessment = llm_result
                result.final_score = result.final_score * 0.7 + llm_score * 0.3
                result.verdict = self._get_verdict(result.final_score)
                result.summary = self._build_summary(result, profile)

        return results
