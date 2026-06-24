"""
Stage 3: Cross-Encoder Reranking with Weighted Multi-Criteria Scoring.

Cross-encoder encodes (JD, Candidate) as a single sequence → captures
fine-grained interactions between requirements and profile content.
Outperforms bi-encoder by 5-10 nDCG points for reranking.

Banking-specific weighting:
- Technical Skills Match: 35%
- Relevant Experience: 30%
- Education Fit: 15%
- Certifications: 12%
- Career Trajectory: 8%

Also computes section-by-section subscores for explainability.
"""

from __future__ import annotations
import re
import os
import json
import numpy as np
from typing import Optional
from loguru import logger

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

from scraper.extractors.data_models import LinkedInProfile
from matcher.models.data_models import JobDescription, MatchResult
from matcher.normalizer.profile_normalizer import ProfileNormalizer, EDUCATION_LEVEL_HIERARCHY, infer_education_level
from matcher.normalizer.jd_parser import FINANCE_TERM_ALIASES

LLM_MODEL = "claude-haiku-4-5-20251001"

_LLM_SCORE_PROMPT = """You are a technical recruiter. Score how well this candidate matches the job.

JOB: {jd_text}

CANDIDATE: {profile_text}

Return ONLY a JSON object (no markdown):
{{"score": <integer 0-100>, "reason": "<one sentence>"}}

Score guide: 90-100=perfect match, 70-89=strong, 50-69=partial, 30-49=weak, 0-29=no match."""

# Banking sector scoring weights
WEIGHTS = {
    "skills": 0.35,
    "experience": 0.30,
    "education": 0.15,
    "certifications": 0.12,
    "career_trajectory": 0.08,
}


def _skill_overlap_score(
    profile_skills: list[str], jd_required_skills: list[str], jd_text: str
) -> tuple[float, list[str], list[str]]:
    """
    Compute skill match score + matching/missing skills.
    Returns (score 0-1, matched_skills, missing_skills).
    """
    if not jd_required_skills and not jd_text:
        return 0.5, [], []

    profile_skills_lower = {s.lower() for s in profile_skills}
    matched = []
    missing = []

    # Check against required skills from JD parser
    for req_skill in jd_required_skills:
        canonical_lower = req_skill.lower()
        aliases = FINANCE_TERM_ALIASES.get(canonical_lower, [canonical_lower])
        all_variants = [canonical_lower] + [a.lower() for a in aliases]

        found = any(variant in profile_skills_lower for variant in all_variants)
        if found:
            matched.append(req_skill)
        else:
            missing.append(req_skill)

    if not jd_required_skills:
        return 0.5, matched, missing

    score = len(matched) / len(jd_required_skills)
    return score, matched, missing


def _experience_score(
    profile: LinkedInProfile, jd: JobDescription, derived: dict
) -> float:
    """Score based on relevant experience depth and recency."""
    min_yoe = jd.hard_criteria.min_years_experience
    candidate_yoe = derived["total_years_experience"]
    banking_yoe = derived["banking_years_experience"]

    # Years of experience score (up to 1.0 for 2x required experience)
    if min_yoe > 0:
        yoe_score = min(1.0, candidate_yoe / (min_yoe * 2))
    else:
        # If no requirement specified, use absolute years (capped at 10)
        yoe_score = min(1.0, candidate_yoe / 10)

    # Banking-specific experience bonus
    banking_ratio = banking_yoe / max(candidate_yoe, 1)
    banking_bonus = banking_ratio * 0.3

    # Check if JD keywords appear in experience descriptions
    jd_words = set(re.findall(r"\b\w{4,}\b", jd.description.lower()))
    exp_words = set()
    for exp in profile.experience:
        exp_words.update(re.findall(r"\b\w{4,}\b", (exp.title + " " + exp.description).lower()))

    overlap_ratio = len(jd_words & exp_words) / max(len(jd_words), 1)
    content_score = min(1.0, overlap_ratio * 3)  # scale up

    final = yoe_score * 0.5 + banking_bonus * 0.2 + content_score * 0.3
    return min(1.0, final)


def _education_score(derived: dict, jd: JobDescription) -> float:
    """Score based on education level vs requirement."""
    required_level = jd.hard_criteria.required_education_level
    candidate_level_num = derived.get("education_level_num", 0)

    if not required_level:
        required_num = 2  # Assume bachelor if not specified
    else:
        required_num = EDUCATION_LEVEL_HIERARCHY.get(required_level.lower(), 2)

    if candidate_level_num >= required_num + 1:
        return 1.0  # Exceeded requirements
    elif candidate_level_num == required_num:
        return 0.85
    elif candidate_level_num == required_num - 1:
        return 0.4
    else:
        return 0.1


def _certification_score(profile: LinkedInProfile, jd: JobDescription) -> float:
    """Score based on certification matches."""
    required_certs = jd.hard_criteria.required_certifications
    if not required_certs:
        return 0.5  # Neutral if no certs required

    profile_cert_text = " ".join(profile.certifications).lower()
    profile_skill_text = " ".join(s.name for s in profile.skills).lower()
    search_text = profile_cert_text + " " + profile_skill_text

    matches = sum(
        1 for cert in required_certs
        if cert.lower().split()[0] in search_text  # "CFA Level 3" → check "cfa"
    )
    return matches / len(required_certs)


def _career_trajectory_score(profile: LinkedInProfile, derived: dict) -> float:
    """
    Score based on career progression signals:
    - Seniority level increasing over time
    - Stable tenure (not job-hopping)
    - Relevant industry exposure
    """
    if not profile.experience:
        return 0.3

    # Job stability: average tenure > 1.5 years is positive
    avg_tenure = derived.get("avg_tenure_years", 0)
    stability_score = min(1.0, avg_tenure / 3.0)  # 3 years = perfect stability

    # Seniority progression: check if titles suggest upward movement
    seniority_keywords = {
        "junior": 1, "associate": 2, "analyst": 2, "senior": 3,
        "lead": 4, "manager": 4, "director": 5, "vp": 5, "head": 6, "chief": 7,
    }
    levels = []
    for exp in profile.experience:
        title_lower = exp.title.lower()
        max_level = 1
        for kw, level in seniority_keywords.items():
            if kw in title_lower:
                max_level = max(max_level, level)
        levels.append(max_level)

    if len(levels) >= 2:
        # Positive if generally increasing (allow some dips)
        progression = sum(1 for i in range(1, len(levels)) if levels[i] >= levels[i - 1])
        progression_score = progression / (len(levels) - 1)
    else:
        progression_score = 0.5

    return stability_score * 0.5 + progression_score * 0.5


class CrossEncoderReranker:
    """
    Stage 3 reranker: combines LLM holistic score with explicit
    section-by-section scoring for interpretability.
    """

    def __init__(self, mock_mode: bool = False):
        self.mock_mode = mock_mode
        self._client: Optional[object] = None
        self._normalizer = ProfileNormalizer()

        if not mock_mode and HAS_ANTHROPIC:
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if api_key:
                self._client = anthropic.Anthropic(api_key=api_key)
                logger.info(f"Cross-encoder LLM initialized: {LLM_MODEL}")
            else:
                logger.warning("ANTHROPIC_API_KEY not set — cross-encoder using keyword fallback")

    def _llm_score(self, jd_text: str, profile_text: str) -> tuple[float, str]:
        """Call LLM to get holistic match score (0-1) + one-line reason."""
        if self.mock_mode or self._client is None:
            # Keyword overlap fallback
            jd_words = set(jd_text.lower().split())
            profile_words = set(profile_text.lower().split())
            overlap = len(jd_words & profile_words) / max(len(jd_words), 1)
            return min(1.0, overlap * 2.5 + 0.3), ""

        try:
            resp = self._client.messages.create(
                model=LLM_MODEL,
                max_tokens=128,
                messages=[{
                    "role": "user",
                    "content": _LLM_SCORE_PROMPT.format(
                        jd_text=jd_text,
                        profile_text=profile_text,
                    ),
                }],
            )
            text = resp.content[0].text.strip()
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if m:
                data = json.loads(m.group())
                score = max(0, min(100, int(data.get("score", 50)))) / 100.0
                reason = data.get("reason", "")
                return score, reason
        except Exception as e:
            logger.warning(f"LLM score failed: {e}")
        return 0.5, ""

    def rerank(
        self,
        jd: JobDescription,
        profiles: list[LinkedInProfile],
        top_k: int = 20,
    ) -> list[MatchResult]:
        """
        Score and rerank top candidates with detailed subscores.
        Returns top_k MatchResult objects sorted by final_score descending.
        """
        results = []
        # Compact JD query (~40 tokens) so pair fits in 128-token context
        skills = ", ".join(jd.hard_criteria.required_skills[:8]) if jd.hard_criteria.required_skills else ""
        yoe_str = f"{jd.hard_criteria.min_years_experience:.0f}+ years" if jd.hard_criteria.min_years_experience else ""
        jd_compact_parts = [jd.title]
        if skills:
            jd_compact_parts.append(f"Skills: {skills}")
        if yoe_str:
            jd_compact_parts.append(yoe_str)
        jd_text = " | ".join(jd_compact_parts)

        for profile in profiles[:top_k]:
            normalized = self._normalizer.normalize(profile)
            derived = normalized["derived_features"]
            profile_text = self._normalizer.compact_text(profile)

            # LLM holistic score
            llm_score, llm_reason = self._llm_score(jd_text, profile_text)

            # Section-by-section scores
            skill_score, matched_skills, missing_skills = _skill_overlap_score(
                [s.name for s in profile.skills],
                jd.hard_criteria.required_skills,
                jd.description,
            )
            exp_score = _experience_score(profile, jd, derived)
            edu_score = _education_score(derived, jd)
            cert_score = _certification_score(profile, jd)
            career_score = _career_trajectory_score(profile, derived)

            section_score = (
                skill_score * WEIGHTS["skills"] +
                exp_score * WEIGHTS["experience"] +
                edu_score * WEIGHTS["education"] +
                cert_score * WEIGHTS["certifications"] +
                career_score * WEIGHTS["career_trajectory"]
            )

            # Blend: LLM (50%) + rule-based section scoring (50%)
            final_score = (llm_score * 0.5 + section_score * 0.5) * 100

            results.append(MatchResult(
                profile_id=profile.profile_id,
                job_id=jd.job_id,
                candidate_name=profile.full_name,
                passed_hard_filter=True,
                skills_score=round(skill_score * 100, 1),
                experience_score=round(exp_score * 100, 1),
                education_score=round(edu_score * 100, 1),
                certification_score=round(cert_score * 100, 1),
                career_trajectory_score=round(career_score * 100, 1),
                final_score=round(final_score, 1),
                top_matching_skills=matched_skills[:5],
                skill_gaps=missing_skills[:5],
                llm_narrative=llm_reason,
                confidence=round((llm_score + section_score) / 2, 3),
                stage_reached="cross_encoder",
            ))

        # Sort by final_score descending, take top_k
        results.sort(key=lambda r: r.final_score, reverse=True)
        for i, result in enumerate(results[:top_k]):
            result.rank = i + 1

        logger.info(
            f"Cross-encoder reranked {len(profiles)} → top-{min(top_k, len(results))} "
            f"(best: {results[0].final_score:.1f}/100 for {results[0].candidate_name})"
        )
        return results[:top_k]
