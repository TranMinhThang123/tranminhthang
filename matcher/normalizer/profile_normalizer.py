"""
Profile Normalizer: converts structured LinkedIn profile JSON → text narrative for NLP.

Key normalization steps:
1. Serialize all profile fields into a coherent text document
2. Normalize skills using finance domain aliases
3. Compute derived features (total YoE, years in banking, etc.)
"""

from __future__ import annotations
from scraper.extractors.data_models import LinkedInProfile
from matcher.normalizer.jd_parser import FINANCE_TERM_ALIASES


EDUCATION_LEVEL_HIERARCHY = {"phd": 4, "mba": 3, "master": 3, "bachelor": 2, "associate": 1}

EDU_DEGREE_MAPPING = {
    "bachelor": ["bs", "ba", "bsc", "b.s.", "b.a.", "undergraduate", "bachelor"],
    "master": ["ms", "ma", "msc", "m.s.", "master", "m.eng"],
    "mba": ["mba", "master of business"],
    "phd": ["phd", "ph.d", "doctor", "doctoral"],
}


def normalize_skill(skill_name: str) -> str:
    """Normalize a skill name to its canonical finance domain term."""
    skill_lower = skill_name.lower().strip()
    for canonical, aliases in FINANCE_TERM_ALIASES.items():
        if skill_lower == canonical or skill_lower in [a.lower() for a in aliases]:
            return canonical
    return skill_name


def infer_education_level(degree: str) -> str:
    """Infer education hierarchy level from degree string."""
    if not degree:
        return "unknown"
    degree_lower = degree.lower()
    for level, patterns in EDU_DEGREE_MAPPING.items():
        if any(p in degree_lower for p in patterns):
            return level
    return "bachelor"  # default assumption


class ProfileNormalizer:
    """
    Converts a LinkedInProfile (structured) to a text representation
    suitable for embedding and comparison with JD text.
    """

    def normalize(self, profile: LinkedInProfile) -> dict:
        """
        Returns a dict with:
        - full_text: complete text narrative for holistic embedding
        - skills_text: skills section only
        - experience_text: experience section only
        - education_text: education + certifications section
        - derived_features: numeric features for scoring
        """
        skills_text = self._build_skills_text(profile)
        experience_text = self._build_experience_text(profile)
        education_text = self._build_education_text(profile)

        full_text = (
            f"Candidate: {profile.full_name}\n"
            f"Current Position: {profile.current_title or 'N/A'} at {profile.current_company or 'N/A'}\n"
            f"\n{skills_text}\n\n{experience_text}\n\n{education_text}"
        )

        if profile.about:
            full_text += f"\n\nAbout: {profile.about[:500]}"

        derived = self._compute_derived_features(profile)

        return {
            "full_text": full_text,
            "skills_text": skills_text,
            "experience_text": experience_text,
            "education_text": education_text,
            "derived_features": derived,
        }

    def _build_skills_text(self, profile: LinkedInProfile) -> str:
        if not profile.skills:
            return "Skills: None listed"

        normalized_skills = []
        for skill in profile.skills:
            canonical = normalize_skill(skill.name)
            if skill.endorsements > 10:
                normalized_skills.append(f"{canonical} (highly endorsed: {skill.endorsements})")
            elif skill.endorsements > 0:
                normalized_skills.append(f"{canonical} ({skill.endorsements} endorsements)")
            else:
                normalized_skills.append(canonical)

        return "Skills: " + ", ".join(normalized_skills)

    def _build_experience_text(self, profile: LinkedInProfile) -> str:
        if not profile.experience:
            return "Experience: None listed"

        parts = []
        for exp in profile.experience:
            duration = f"{exp.duration_years:.1f} years" if exp.duration_years > 0 else ""
            entry = f"• {exp.title} at {exp.company}"
            if duration:
                entry += f" ({duration})"
            if exp.start_date:
                entry += f" [{exp.start_date} – {exp.end_date or 'Present'}]"
            if exp.description:
                entry += f"\n  {exp.description[:300]}"
            parts.append(entry)

        return "Work History:\n" + "\n".join(parts)

    def _build_education_text(self, profile: LinkedInProfile) -> str:
        parts = []
        for edu in profile.education:
            entry = f"• {edu.degree or 'Degree'}"
            if edu.field_of_study:
                entry += f" in {edu.field_of_study}"
            entry += f" from {edu.institution}"
            if edu.end_year:
                entry += f" ({edu.end_year})"
            parts.append(entry)

        edu_text = "Education:\n" + "\n".join(parts) if parts else "Education: Not specified"

        if profile.certifications:
            edu_text += "\nCertifications: " + ", ".join(profile.certifications)

        return edu_text

    def compact_text(self, profile: LinkedInProfile) -> str:
        """
        Compact profile representation targeting ~60 tokens.
        Used by bi-encoder and cross-encoder to stay within 128-token context.
        Format: title | company | Xy exp | Skills: ... | Education: ...
        """
        title = profile.current_title or "N/A"
        company = profile.current_company or "N/A"
        yoe = profile.total_years_experience
        top_skills = ", ".join(
            normalize_skill(s.name) for s in profile.skills[:10]
        ) or "N/A"
        edu = "N/A"
        for e in profile.education:
            level = infer_education_level(e.degree or "")
            if level != "unknown":
                edu = f"{e.degree or level} {e.institution or ''}".strip()
                break
        certs = ", ".join(profile.certifications[:3]) if profile.certifications else ""
        parts = [
            f"{title} at {company}",
            f"{yoe:.0f}y exp",
            f"Skills: {top_skills}",
            f"Edu: {edu}",
        ]
        if certs:
            parts.append(f"Certs: {certs}")
        return " | ".join(parts)

    def _compute_derived_features(self, profile: LinkedInProfile) -> dict:
        total_yoe = profile.total_years_experience

        # Years in banking/finance specifically
        finance_keywords = ["bank", "finance", "financial", "investment", "trading", "risk", "capital"]
        banking_yoe = sum(
            e.duration_years
            for e in profile.experience
            if any(kw in (e.company + " " + e.title).lower() for kw in finance_keywords)
        )

        # Education level
        max_edu_level = "unknown"
        max_level_num = 0
        for edu in profile.education:
            level = infer_education_level(edu.degree or "")
            level_num = EDUCATION_LEVEL_HIERARCHY.get(level, 0)
            if level_num > max_level_num:
                max_level_num = level_num
                max_edu_level = level

        return {
            "total_years_experience": total_yoe,
            "banking_years_experience": banking_yoe,
            "num_skills": len(profile.skills),
            "num_endorsed_skills": sum(1 for s in profile.skills if s.endorsements > 0),
            "max_endorsements": max((s.endorsements for s in profile.skills), default=0),
            "num_certifications": len(profile.certifications),
            "education_level": max_edu_level,
            "education_level_num": max_level_num,
            "has_graduate_degree": max_level_num >= 3,
            "has_doctoral_degree": max_level_num >= 4,
            "num_companies": len(set(e.company for e in profile.experience)),
            "avg_tenure_years": total_yoe / len(profile.experience) if profile.experience else 0,
        }
