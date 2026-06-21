"""
Tier 3 - LLM Deep Profile Analysis (Top candidates only).

Uses Claude API for chain-of-thought evaluation to find the
"true nature" of a candidate's profile — distinguishing genuine
expertise from inflated/washed claims.

Applied only to top 20-50 candidates after Tier 1+2 filtering
to keep API costs manageable (~$0.01-0.03 per profile).
"""

from __future__ import annotations
import json
import os
import re
from typing import Optional
from loguru import logger

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

from scraper.extractors.data_models import LinkedInProfile


LLM_MODEL = "claude-sonnet-4-6"

CREDIBILITY_SYSTEM_PROMPT = """You are a highly experienced senior HR director and banking industry expert.
Your specialty is detecting inflated, exaggerated, or fabricated LinkedIn profiles in the banking/finance sector.

You have seen thousands of profiles from:
- Genuine senior banking professionals (specific, concrete achievements, technical terminology)
- Mid-level professionals exaggerating their seniority
- Entry-level candidates inflating their experience
- Candidates using AI to generate impressive-sounding but hollow descriptions

Your job is to find the "true nature" (bản chất thật) of a candidate's profile.
Be direct, evidence-based, and specific. Reference actual profile content in your analysis."""

CREDIBILITY_PROMPT_TEMPLATE = """Analyze this LinkedIn profile for credibility and authenticity.

## PROFILE
Name: {name}
Current Title: {current_title} at {current_company}

Work History:
{experience_text}

Skills (top 15):
{skills_text}

Education:
{education_text}

About:
{about_text}

## CHAIN-OF-THOUGHT ANALYSIS

Evaluate the following dimensions step by step:

1. **Title vs. Responsibilities**: Do the job titles match the described responsibilities?
   Does "Manager" actually manage people? Does "VP" demonstrate VP-level scope?

2. **Skill vs. Work Evidence**: Are the claimed skills actually demonstrated in work descriptions?
   Or are they just listed without concrete examples?

3. **Career Progression Logic**: Is the career trajectory realistic and coherent?
   Does seniority increase over time? Are transitions explained?

4. **Quantitative Claims**: Are numerical achievements (%, $, team size) specific and plausible?
   Or vague and unverifiable?

5. **Buzzword vs. Substance**: What's the ratio of generic buzzwords to specific technical content?

6. **True Profile Nature**: Based on all evidence, what is this candidate's ACTUAL level?

Return your analysis as JSON:
{{
  "true_nature": "<what this candidate really is, in 1-2 sentences>",
  "actual_seniority_level": "junior" | "mid" | "senior" | "executive",
  "claimed_vs_actual_gap": "none" | "minor" | "moderate" | "severe",
  "credibility_score": <integer 0-100>,
  "authenticity_signals": ["<signal 1>", "<signal 2>"],
  "red_flags": ["<red flag 1>"] or [],
  "verdict": "GENUINE" | "MILD_INFLATION" | "SIGNIFICANT_INFLATION" | "FABRICATED",
  "recommendation": "ACCEPT" | "REVIEW" | "REJECT"
}}"""


class LLMCredibilityJudge:
    """
    Uses Claude to assess profile authenticity using chain-of-thought reasoning.
    """

    def __init__(self, api_key: Optional[str] = None, mock_mode: bool = False):
        self.mock_mode = mock_mode
        self._client: Optional[object] = None

        if not mock_mode:
            api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
            if api_key and HAS_ANTHROPIC:
                self._client = anthropic.Anthropic(api_key=api_key)
                logger.info("LLM credibility judge initialized")
            else:
                logger.warning("No Anthropic API key or library; using mock mode")
                self.mock_mode = True

    def judge(self, profile: LinkedInProfile) -> dict:
        """
        Evaluate profile credibility.
        Returns dict with credibility_score, verdict, true_nature, etc.
        """
        prompt = self._build_prompt(profile)

        if self.mock_mode or self._client is None:
            return self._mock_judgment(profile)

        return self._call_claude(prompt)

    def _build_prompt(self, profile: LinkedInProfile) -> str:
        experience_lines = []
        for exp in profile.experience[:5]:  # Top 5 roles
            line = f"• {exp.title} at {exp.company}"
            if exp.duration_years > 0:
                line += f" ({exp.duration_years:.1f}y)"
            if exp.description:
                line += f"\n  {exp.description[:300]}"
            experience_lines.append(line)

        skills_text = ", ".join(
            f"{s.name}({s.endorsements})" if s.endorsements else s.name
            for s in profile.skills[:15]
        )

        edu_lines = [
            f"• {e.degree or 'Degree'} from {e.institution} ({e.end_year or ''})"
            for e in profile.education
        ]

        return CREDIBILITY_PROMPT_TEMPLATE.format(
            name=profile.full_name,
            current_title=profile.current_title or "N/A",
            current_company=profile.current_company or "N/A",
            experience_text="\n".join(experience_lines) or "No work history",
            skills_text=skills_text or "No skills listed",
            education_text="\n".join(edu_lines) or "No education listed",
            about_text=(profile.about or "No about section")[:400],
        )

    def _call_claude(self, prompt: str) -> dict:
        try:
            response = self._client.messages.create(
                model=LLM_MODEL,
                max_tokens=700,
                system=CREDIBILITY_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text
            json_match = re.search(r"\{.*\}", text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            return {"credibility_score": 50, "verdict": "REVIEW", "true_nature": "Unable to parse response"}
        except Exception as e:
            logger.error(f"Claude API error in credibility judge: {e}")
            return {"credibility_score": 50, "verdict": "REVIEW", "error": str(e)}

    def _mock_judgment(self, profile: LinkedInProfile) -> dict:
        """
        Generate realistic mock credibility judgment based on profile signals.
        Used for demo/testing without real API calls.
        """
        score = 70  # Start with neutral-positive

        # Penalize based on known signals
        total_yoe = profile.total_years_experience

        # Experience richness check
        described_roles = sum(1 for e in profile.experience if len(e.description) > 50)
        total_roles = max(len(profile.experience), 1)
        description_ratio = described_roles / total_roles
        score += int((description_ratio - 0.5) * 20)

        # Skill-to-experience ratio
        skills_per_year = len(profile.skills) / max(total_yoe, 1)
        if skills_per_year > 12:
            score -= 15
        elif skills_per_year < 5:
            score += 5

        # Certification check
        if profile.certifications:
            score += 10

        score = max(20, min(95, score))

        if score >= 75:
            verdict = "GENUINE"
            recommendation = "ACCEPT"
            claimed_gap = "none"
        elif score >= 55:
            verdict = "MILD_INFLATION"
            recommendation = "REVIEW"
            claimed_gap = "minor"
        elif score >= 35:
            verdict = "SIGNIFICANT_INFLATION"
            recommendation = "REVIEW"
            claimed_gap = "moderate"
        else:
            verdict = "FABRICATED"
            recommendation = "REJECT"
            claimed_gap = "severe"

        return {
            "true_nature": (
                f"{profile.full_name} appears to be a "
                f"{'strong' if score >= 70 else 'moderate'} profile with "
                f"{'well-substantiated' if score >= 70 else 'partially supported'} claims."
            ),
            "actual_seniority_level": self._infer_seniority(profile),
            "claimed_vs_actual_gap": claimed_gap,
            "credibility_score": score,
            "authenticity_signals": [
                "Work descriptions present" if description_ratio > 0.5 else "Thin work descriptions",
                f"Certifications: {', '.join(profile.certifications[:2])}" if profile.certifications else "No certifications listed",
            ],
            "red_flags": [] if score >= 60 else [
                "Limited substantive work descriptions",
                "High skill count relative to experience",
            ],
            "verdict": verdict,
            "recommendation": recommendation,
        }

    def _infer_seniority(self, profile: LinkedInProfile) -> str:
        if not profile.current_title:
            return "mid"
        title_lower = profile.current_title.lower()
        if any(kw in title_lower for kw in ["chief", "ceo", "coo", "cto", "cfo"]):
            return "executive"
        if any(kw in title_lower for kw in ["director", "vp", "vice president", "head of"]):
            return "senior"
        if any(kw in title_lower for kw in ["manager", "lead", "senior", "principal"]):
            return "mid"
        return "junior"
