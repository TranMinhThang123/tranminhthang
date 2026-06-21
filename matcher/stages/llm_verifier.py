"""
Stage 4: LLM Verification + Explainability (Top-10 candidates only).

Uses Claude API (claude-sonnet-4-6) for:
1. Narrative assessment: culture fit, growth potential, red flags
2. Gap analysis: what JD requires that candidate doesn't have
3. "True nature" assessment: what this candidate really is
4. Explainable match rationale for recruiter review

Cost: ~$0.005-0.01 per candidate (applied to top-10 only, not full pool).
"""

from __future__ import annotations
import json
import os
from typing import Optional
from loguru import logger

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

from scraper.extractors.data_models import LinkedInProfile
from matcher.models.data_models import JobDescription, MatchResult
from matcher.normalizer.profile_normalizer import ProfileNormalizer


LLM_MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """You are a senior banking recruitment specialist at a top Vietnamese commercial bank (Techcombank).
Your role is to provide deep analytical assessment of candidate profiles for specialized banking positions.

You understand:
- Banking/finance domain expertise (risk management, compliance, credit, treasury, capital markets)
- Vietnamese banking industry context
- How to distinguish genuine expertise from inflated profiles
- What makes a candidate truly suitable vs superficially qualified

Provide objective, evidence-based assessments. Be specific. Cite specific profile elements in your reasoning."""

ASSESSMENT_PROMPT_TEMPLATE = """Assess this candidate for the following banking position:

## JOB DESCRIPTION
Title: {job_title}
Company: {company}

{job_description}

## CANDIDATE PROFILE
{profile_text}

## CURRENT MATCH SCORES (from automated system)
- Skills Match: {skills_score}/100
- Experience: {experience_score}/100
- Education: {education_score}/100
- Certifications: {certification_score}/100

## YOUR TASK
Provide a structured assessment in JSON format:

{{
  "overall_verdict": "STRONG_MATCH" | "GOOD_MATCH" | "POSSIBLE_MATCH" | "WEAK_MATCH",
  "final_score_adjustment": <integer -15 to +15, adjustment to automated score>,
  "narrative_summary": "<2-3 sentences on why this candidate is/isn't suitable>",
  "key_strengths": ["<strength 1>", "<strength 2>", "<strength 3>"],
  "critical_gaps": ["<gap 1>", "<gap 2>"],
  "culture_fit_signals": "<1-2 sentences on organizational fit>",
  "growth_potential": "<1-2 sentences on trajectory and potential>",
  "red_flags": ["<flag 1>"] or [],
  "interviewer_focus_areas": ["<area 1>", "<area 2>"]
}}

Be specific and cite evidence from the profile. Keep each field concise."""


class LLMVerifier:
    """
    Stage 4: LLM-based deep verification for top candidates.

    Applied only to top-10 candidates to minimize API cost while
    maximizing quality of the final shortlist.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = LLM_MODEL,
        mock_mode: bool = False,
    ):
        self.model = model
        self.mock_mode = mock_mode
        self._client: Optional[object] = None
        self._normalizer = ProfileNormalizer()

        if not mock_mode:
            api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
            if api_key and HAS_ANTHROPIC:
                self._client = anthropic.Anthropic(api_key=api_key)
                logger.info(f"LLM verifier initialized with model: {model}")
            else:
                logger.warning(
                    "ANTHROPIC_API_KEY not set or anthropic not installed; "
                    "LLM verifier will use mock responses"
                )
                self.mock_mode = True

    def verify(
        self,
        profile: LinkedInProfile,
        jd: JobDescription,
        preliminary_result: MatchResult,
    ) -> MatchResult:
        """Enrich a MatchResult with LLM narrative assessment."""
        normalized = self._normalizer.normalize(profile)
        profile_text = normalized["full_text"]

        prompt = ASSESSMENT_PROMPT_TEMPLATE.format(
            job_title=jd.title,
            company=jd.company,
            job_description=jd.description[:1500],  # Limit context
            profile_text=profile_text[:2000],
            skills_score=preliminary_result.skills_score,
            experience_score=preliminary_result.experience_score,
            education_score=preliminary_result.education_score,
            certification_score=preliminary_result.certification_score,
        )

        if self.mock_mode or self._client is None:
            assessment = self._mock_assessment(preliminary_result)
        else:
            assessment = self._call_claude(prompt)

        return self._apply_assessment(preliminary_result, assessment)

    def _call_claude(self, prompt: str) -> dict:
        """Call Claude API and parse JSON response."""
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=800,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text

            # Extract JSON from response
            json_match = __import__("re").search(r"\{.*\}", text, __import__("re").DOTALL)
            if json_match:
                return json.loads(json_match.group())
            return {}

        except Exception as e:
            logger.error(f"Claude API error: {e}")
            return {}

    def _mock_assessment(self, result: MatchResult) -> dict:
        """Generate realistic mock assessment based on automated scores."""
        score = result.final_score

        if score >= 75:
            verdict = "STRONG_MATCH"
            adjustment = 5
            narrative = (
                f"{result.candidate_name} demonstrates strong alignment with the position requirements. "
                "Work history shows relevant banking/finance exposure and career progression is solid."
            )
        elif score >= 60:
            verdict = "GOOD_MATCH"
            adjustment = 0
            narrative = (
                f"{result.candidate_name} meets core requirements with some gaps. "
                "Skills profile is relevant but may need development in specific areas."
            )
        elif score >= 45:
            verdict = "POSSIBLE_MATCH"
            adjustment = -5
            narrative = (
                f"{result.candidate_name} shows partial alignment. "
                "Key gaps exist that would require significant onboarding investment."
            )
        else:
            verdict = "WEAK_MATCH"
            adjustment = -10
            narrative = (
                f"{result.candidate_name} does not appear to be a strong fit. "
                "Fundamental skill and experience gaps relative to role requirements."
            )

        return {
            "overall_verdict": verdict,
            "final_score_adjustment": adjustment,
            "narrative_summary": narrative,
            "key_strengths": result.top_matching_skills[:3] or ["Relevant experience", "Industry exposure"],
            "critical_gaps": result.skill_gaps[:2] or [],
            "culture_fit_signals": "Career trajectory suggests alignment with structured banking environment.",
            "growth_potential": "Growth potential appears moderate based on career progression speed.",
            "red_flags": [],
            "interviewer_focus_areas": [
                "Depth of technical skills in key areas",
                "Leadership and team management experience",
            ],
        }

    def _apply_assessment(self, result: MatchResult, assessment: dict) -> MatchResult:
        """Apply LLM assessment to update the MatchResult."""
        if not assessment:
            result.stage_reached = "llm"
            return result

        # Apply score adjustment (bounded)
        adjustment = max(-15, min(15, assessment.get("final_score_adjustment", 0)))
        result.final_score = max(0, min(100, result.final_score + adjustment))

        # Build narrative
        narrative_parts = []
        verdict = assessment.get("overall_verdict", "")
        if verdict:
            narrative_parts.append(f"Verdict: {verdict}")

        summary = assessment.get("narrative_summary", "")
        if summary:
            narrative_parts.append(summary)

        strengths = assessment.get("key_strengths", [])
        if strengths:
            narrative_parts.append("Strengths: " + "; ".join(strengths[:3]))

        gaps = assessment.get("critical_gaps", [])
        if gaps:
            narrative_parts.append("Gaps: " + "; ".join(gaps[:2]))

        red_flags = assessment.get("red_flags", [])
        if red_flags:
            narrative_parts.append("⚠ Red Flags: " + "; ".join(red_flags))

        focus = assessment.get("interviewer_focus_areas", [])
        if focus:
            narrative_parts.append("Interview Focus: " + "; ".join(focus[:2]))

        result.llm_narrative = "\n".join(narrative_parts)
        result.stage_reached = "llm"

        return result

    def verify_batch(
        self,
        profiles_with_results: list[tuple[LinkedInProfile, MatchResult]],
        jd: JobDescription,
        top_n: int = 10,
    ) -> list[MatchResult]:
        """Run LLM verification on top-N candidates only."""
        updated = []
        for i, (profile, result) in enumerate(profiles_with_results[:top_n]):
            logger.info(f"LLM verification {i+1}/{min(top_n, len(profiles_with_results))}: {profile.full_name}")
            updated_result = self.verify(profile, jd, result)
            updated.append(updated_result)

        # Keep remaining results as-is
        for profile, result in profiles_with_results[top_n:]:
            updated.append(result)

        # Re-sort after score adjustments
        updated.sort(key=lambda r: r.final_score, reverse=True)
        for i, r in enumerate(updated):
            r.rank = i + 1

        return updated
