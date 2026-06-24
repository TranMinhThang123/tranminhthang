from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class HardCriteria(BaseModel):
    min_years_experience: float = 0.0
    required_certifications: list[str] = Field(default_factory=list)
    required_education_level: Optional[str] = None  # "bachelor", "master", "phd", "mba"
    required_skills: list[str] = Field(default_factory=list)
    preferred_companies: list[str] = Field(default_factory=list)


class JobDescription(BaseModel):
    job_id: str
    title: str
    company: str
    description: str
    hard_criteria: HardCriteria = Field(default_factory=HardCriteria)
    domain: str = "finance"
    preferred_skills: list[str] = Field(default_factory=list)


class SubScore(BaseModel):
    score: float  # 0.0 - 1.0
    weight: float
    evidence: list[str] = Field(default_factory=list)

    @property
    def weighted_score(self) -> float:
        return self.score * self.weight


class MatchResult(BaseModel):
    profile_id: str
    job_id: str
    candidate_name: str

    # Raw sub-scores (0-100 scale)
    skills_score: float = 0.0
    experience_score: float = 0.0
    education_score: float = 0.0
    certification_score: float = 0.0
    career_trajectory_score: float = 0.0

    # Aggregate
    final_score: float = 0.0  # 0-100
    passed_hard_filter: bool = True

    # Explainability
    top_matching_skills: list[str] = Field(default_factory=list)
    skill_gaps: list[str] = Field(default_factory=list)
    llm_narrative: Optional[str] = None
    confidence: float = 0.0

    # Ranking
    rank: Optional[int] = None
    stage_reached: str = "none"  # "hard_filter", "bi_encoder", "cross_encoder", "llm"

    @property
    def score_breakdown(self) -> dict:
        return {
            "Skills Match (35%)": f"{self.skills_score:.1f}/100",
            "Experience Fit (30%)": f"{self.experience_score:.1f}/100",
            "Education (15%)": f"{self.education_score:.1f}/100",
            "Certifications (12%)": f"{self.certification_score:.1f}/100",
            "Career Trajectory (8%)": f"{self.career_trajectory_score:.1f}/100",
            "Final Score": f"{self.final_score:.1f}/100",
        }
