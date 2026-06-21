"""
Tier 1 - Temporal Consistency Checker.

Detects impossible or suspicious career timelines:
1. Overlapping employment dates (two full-time jobs at same time)
2. Impossible timelines (graduated after first job started)
3. Seniority regression without context (VP → Junior Analyst)
4. Unrealistic tenure claims vs. actual date ranges
"""

from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Optional
from loguru import logger

from scraper.extractors.data_models import LinkedInProfile, ExperienceItem, EducationItem


MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    "january": 1, "february": 2, "march": 3, "april": 4,
    "june": 6, "july": 7, "august": 8, "september": 9,
    "october": 10, "november": 11, "december": 12,
}

SENIORITY_KEYWORDS = {
    "intern": 0, "trainee": 0, "student": 0,
    "junior": 1, "associate": 2, "analyst": 2, "specialist": 2,
    "senior": 3, "lead": 4, "principal": 4,
    "manager": 5, "director": 6,
    "vp": 7, "vice president": 7, "head": 7,
    "svp": 8, "chief": 9, "ceo": 9, "coo": 9, "cto": 9,
}


@dataclass
class TemporalFlag:
    flag_type: str
    severity: str  # "critical", "high", "medium"
    description: str
    penalty: int  # 0-20 penalty points


def _parse_year_month(date_str: str) -> Optional[tuple[int, int]]:
    """Parse 'Jan 2020', '2020', 'January 2020' → (year, month)."""
    if not date_str or date_str.strip().lower() in ["present", "current", "now", ""]:
        return None  # Means current/ongoing

    date_str = date_str.strip().lower()

    # Try YYYY-MM format
    match = re.match(r"(\d{4})[-/](\d{1,2})", date_str)
    if match:
        return int(match.group(1)), int(match.group(2))

    # Try "Mon YYYY" or "Month YYYY"
    match = re.search(r"([a-z]+)\s+(\d{4})", date_str)
    if match:
        month_str = match.group(1)
        year = int(match.group(2))
        month = MONTH_NAMES.get(month_str, 6)  # default to June if unknown
        return year, month

    # Just year
    match = re.match(r"(\d{4})", date_str)
    if match:
        return int(match.group(1)), 6  # default to mid-year

    return None


def _to_float_years(ym: tuple[int, int]) -> float:
    return ym[0] + (ym[1] - 1) / 12.0


def _get_seniority_level(title: str) -> int:
    title_lower = title.lower()
    max_level = 0
    for keyword, level in SENIORITY_KEYWORDS.items():
        if keyword in title_lower:
            max_level = max(max_level, level)
    return max_level


class TemporalChecker:
    """Checks career timeline for logical and factual inconsistencies."""

    def check(self, profile: LinkedInProfile) -> list[TemporalFlag]:
        flags = []

        flags.extend(self._check_overlapping_jobs(profile.experience))
        flags.extend(self._check_graduation_vs_first_job(profile))
        flags.extend(self._check_seniority_regression(profile.experience))
        flags.extend(self._check_unrealistic_skill_tenure(profile))

        if flags:
            logger.debug(
                f"Temporal flags for {profile.full_name}: "
                f"{[f.flag_type for f in flags]}"
            )

        return flags

    def _check_overlapping_jobs(
        self, experience: list[ExperienceItem]
    ) -> list[TemporalFlag]:
        flags = []
        date_ranges = []

        for exp in experience:
            start_ym = _parse_year_month(exp.start_date or "")
            end_ym = _parse_year_month(exp.end_date or "")

            if start_ym is None:
                continue

            start_float = _to_float_years(start_ym)
            end_float = _to_float_years(end_ym) if end_ym else 9999.0
            date_ranges.append((start_float, end_float, exp.title, exp.company))

        # Check all pairs for overlap
        for i in range(len(date_ranges)):
            for j in range(i + 1, len(date_ranges)):
                s1, e1, t1, c1 = date_ranges[i]
                s2, e2, t2, c2 = date_ranges[j]

                # Overlap if start of one is before end of other AND vice versa
                # Allow up to 3 months overlap (legitimate transition periods)
                overlap = min(e1, e2) - max(s1, s2)
                if overlap > 0.25:  # > 3 months overlap
                    flags.append(TemporalFlag(
                        flag_type="date_overlap",
                        severity="high",
                        description=(
                            f"Overlapping employment: '{t1}' at {c1} overlaps with "
                            f"'{t2}' at {c2} by ~{overlap:.1f} years"
                        ),
                        penalty=15,
                    ))

        return flags

    def _check_graduation_vs_first_job(
        self, profile: LinkedInProfile
    ) -> list[TemporalFlag]:
        flags = []

        # Find earliest graduation year
        grad_years = [
            edu.end_year for edu in profile.education
            if edu.end_year is not None
        ]
        if not grad_years:
            return flags

        earliest_grad = min(grad_years)

        # Find earliest job start
        job_starts = []
        for exp in profile.experience:
            start_ym = _parse_year_month(exp.start_date or "")
            if start_ym:
                job_starts.append(start_ym[0])

        if not job_starts:
            return flags

        earliest_job = min(job_starts)

        # Flag if graduated more than 2 years after starting first job
        if earliest_grad - earliest_job > 2:
            flags.append(TemporalFlag(
                flag_type="impossible_timeline",
                severity="medium",
                description=(
                    f"First job ({earliest_job}) started {earliest_grad - earliest_job} years "
                    f"before graduation ({earliest_grad}). May indicate date error or fabrication."
                ),
                penalty=10,
            ))

        return flags

    def _check_seniority_regression(
        self, experience: list[ExperienceItem]
    ) -> list[TemporalFlag]:
        """Flag VP → Analyst type unexplained regressions."""
        flags = []
        if len(experience) < 2:
            return flags

        # Sort by start date (most recent first is typical LinkedIn order)
        dated_exp = []
        for exp in experience:
            start_ym = _parse_year_month(exp.start_date or "")
            if start_ym:
                dated_exp.append((start_ym, exp))

        if len(dated_exp) < 2:
            return flags

        dated_exp.sort(key=lambda x: x[0], reverse=False)  # chronological order

        levels = [(d, _get_seniority_level(exp.title), exp.title) for d, exp in dated_exp]

        for i in range(1, len(levels)):
            _, prev_level, prev_title = levels[i - 1]
            _, curr_level, curr_title = levels[i]

            # Large drop (>2 levels) without indication of career change
            if prev_level - curr_level >= 3:
                flags.append(TemporalFlag(
                    flag_type="seniority_regression",
                    severity="medium",
                    description=(
                        f"Unexplained seniority drop: '{prev_title}' → '{curr_title}' "
                        f"(level drop: {prev_level} → {curr_level})"
                    ),
                    penalty=10,
                ))

        return flags

    def _check_unrealistic_skill_tenure(
        self, profile: LinkedInProfile
    ) -> list[TemporalFlag]:
        """Flag profiles claiming expert status in many skills with short career."""
        flags = []
        total_yoe = profile.total_years_experience
        skill_count = len(profile.skills)

        # More than 30 skills with less than 3 years experience is suspicious
        if total_yoe < 3 and skill_count > 30:
            flags.append(TemporalFlag(
                flag_type="skill_inflation",
                severity="medium",
                description=(
                    f"Unusual skill count: {skill_count} skills claimed with only "
                    f"{total_yoe:.1f} years of experience"
                ),
                penalty=8,
            ))

        return flags
