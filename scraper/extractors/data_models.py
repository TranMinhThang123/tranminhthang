from __future__ import annotations
from datetime import date
from typing import Optional
from pydantic import BaseModel, Field


class SkillItem(BaseModel):
    name: str
    endorsements: int = 0


class ExperienceItem(BaseModel):
    title: str
    company: str
    start_date: Optional[str] = None  # "YYYY-MM" or "YYYY"
    end_date: Optional[str] = None    # "YYYY-MM", "YYYY", or "Present"
    duration_years: float = 0.0
    description: str = ""
    location: Optional[str] = None


class EducationItem(BaseModel):
    institution: str
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    start_year: Optional[int] = None
    end_year: Optional[int] = None
    activities: str = ""


class LinkedInProfile(BaseModel):
    profile_id: str
    full_name: str
    current_title: Optional[str] = None
    current_company: Optional[str] = None
    location: Optional[str] = None
    about: str = ""
    skills: list[SkillItem] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    scraped_at: Optional[str] = None
    profile_url: Optional[str] = None

    @property
    def total_years_experience(self) -> float:
        return sum(e.duration_years for e in self.experience)

    @property
    def top_skills(self) -> list[str]:
        sorted_skills = sorted(self.skills, key=lambda s: s.endorsements, reverse=True)
        return [s.name for s in sorted_skills[:10]]

    def to_text_narrative(self) -> str:
        """Convert structured profile to text for NLP embedding."""
        parts = []

        if self.current_title:
            parts.append(f"Current Position: {self.current_title}")
        if self.current_company:
            parts.append(f"at {self.current_company}")

        if self.about:
            parts.append(f"\nAbout: {self.about}")

        if self.skills:
            skill_strs = [
                f"{s.name} ({s.endorsements} endorsements)" if s.endorsements > 0 else s.name
                for s in self.skills
            ]
            parts.append(f"\nSkills: {', '.join(skill_strs)}")

        if self.experience:
            exp_parts = []
            for e in self.experience:
                duration = f"{e.duration_years:.1f}y" if e.duration_years > 0 else ""
                exp_str = f"{e.title} at {e.company}"
                if duration:
                    exp_str += f" ({duration})"
                if e.description:
                    exp_str += f": {e.description[:200]}"
                exp_parts.append(exp_str)
            parts.append(f"\nExperience: {'; '.join(exp_parts)}")

        if self.education:
            edu_parts = []
            for edu in self.education:
                edu_str = f"{edu.degree or 'Degree'}"
                if edu.field_of_study:
                    edu_str += f" in {edu.field_of_study}"
                edu_str += f" from {edu.institution}"
                if edu.end_year:
                    edu_str += f" ({edu.end_year})"
                edu_parts.append(edu_str)
            parts.append(f"\nEducation: {'; '.join(edu_parts)}")

        if self.certifications:
            parts.append(f"\nCertifications: {', '.join(self.certifications)}")

        return "\n".join(parts)


class SearchResult(BaseModel):
    query: str
    keyword: str
    profiles: list[LinkedInProfile] = Field(default_factory=list)
    total_found: int = 0
    pages_scraped: int = 0
