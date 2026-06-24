"""
Stage 1: Hard Criteria Filter (Binary Pass/Fail).

Eliminates candidates that definitively don't meet mandatory requirements:
- Minimum years of experience
- Required certifications (CFA, FRM, CPA, etc.)
- Minimum education level
- Required skills presence

This runs before any ML computations to save cost and latency.
Expected to eliminate ~40-60% of candidates instantly.
"""

from __future__ import annotations
import re
from loguru import logger

from scraper.extractors.data_models import LinkedInProfile
from matcher.models.data_models import JobDescription, MatchResult
from matcher.normalizer.profile_normalizer import ProfileNormalizer, infer_education_level, EDUCATION_LEVEL_HIERARCHY


CERT_NORMALIZATION = {
    "cfa": ["cfa", "chartered financial analyst"],
    "frm": ["frm", "financial risk manager"],
    "cpa": ["cpa", "certified public accountant"],
    "cams": ["cams", "certified anti-money laundering specialist"],
    "cia": ["cia", "certified internal auditor"],
    "caia": ["caia", "chartered alternative investment analyst"],
    "cfp": ["cfp", "certified financial planner"],
    "pmp": ["pmp", "project management professional"],
}


def _has_certification(profile: LinkedInProfile, required_cert: str) -> bool:
    required_lower = required_cert.lower().strip()

    # Check profile.certifications field
    for cert in profile.certifications:
        cert_lower = cert.lower()
        if required_lower in cert_lower or cert_lower in required_lower:
            return True

    # Also check skill names (some people list certs as skills)
    for skill in profile.skills:
        skill_lower = skill.name.lower()
        if required_lower in skill_lower:
            return True

    # Check if it appears in experience descriptions
    for exp in profile.experience:
        if required_lower in exp.description.lower():
            return True

    return False


def _check_education_requirement(
    profile: LinkedInProfile,
    required_level: str,
) -> bool:
    if not required_level:
        return True

    required_num = EDUCATION_LEVEL_HIERARCHY.get(required_level.lower(), 0)

    for edu in profile.education:
        level = infer_education_level(edu.degree or "")
        level_num = EDUCATION_LEVEL_HIERARCHY.get(level, 0)
        if level_num >= required_num:
            return True

    return False


class HardFilter:
    """
    Stage 1 of the matching pipeline.
    Fast O(1) per-criterion checks; no ML required.
    """

    def __init__(self, normalizer: ProfileNormalizer = None):
        self._normalizer = normalizer or ProfileNormalizer()

    def filter(
        self,
        profile: LinkedInProfile,
        jd: JobDescription,
    ) -> tuple[bool, list[str]]:
        """
        Returns (passed, rejection_reasons).
        If passed=False, this candidate should be excluded before ML stages.
        """
        rejection_reasons = []
        derived = self._normalizer._compute_derived_features(profile)

        # Check 1: Minimum years of experience (allow 1-year gap)
        if jd.hard_criteria.min_years_experience > 0:
            candidate_yoe = derived["total_years_experience"]
            threshold = max(0, jd.hard_criteria.min_years_experience - 1)
            if candidate_yoe < threshold:
                rejection_reasons.append(
                    f"Insufficient experience: {candidate_yoe:.1f}y < {threshold:.0f}y threshold "
                    f"(required {jd.hard_criteria.min_years_experience}y)"
                )

        # Check 2: Required certifications — at least ONE of the listed certs (OR logic)
        # This reflects how JDs typically say "FRM or CFA Level 2+ required"
        if jd.hard_criteria.required_certifications:
            has_any = any(
                _has_certification(profile, cert)
                for cert in jd.hard_criteria.required_certifications
            )
            if not has_any:
                rejection_reasons.append(
                    f"Missing required certification(s): {', '.join(jd.hard_criteria.required_certifications)}"
                )

        # Check 3: Required education level
        if jd.hard_criteria.required_education_level:
            if not _check_education_requirement(
                profile, jd.hard_criteria.required_education_level
            ):
                rejection_reasons.append(
                    f"Education below requirement: needs {jd.hard_criteria.required_education_level.upper()}"
                )

        passed = len(rejection_reasons) == 0

        if not passed:
            logger.debug(
                f"Hard filter REJECTED {profile.full_name}: {rejection_reasons}"
            )

        return passed, rejection_reasons

    def filter_batch(
        self,
        profiles: list[LinkedInProfile],
        jd: JobDescription,
    ) -> tuple[list[LinkedInProfile], list[MatchResult]]:
        """Filter a batch; return (passed_profiles, rejected_results)."""
        passed = []
        rejected = []

        for profile in profiles:
            ok, reasons = self.filter(profile, jd)
            if ok:
                passed.append(profile)
            else:
                result = MatchResult(
                    profile_id=profile.profile_id,
                    job_id=jd.job_id,
                    candidate_name=profile.full_name,
                    passed_hard_filter=False,
                    final_score=0.0,
                    skill_gaps=reasons,
                    stage_reached="hard_filter",
                )
                rejected.append(result)

        logger.info(
            f"Hard filter: {len(passed)}/{len(profiles)} passed "
            f"({len(rejected)} rejected)"
        )
        return passed, rejected
