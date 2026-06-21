"""
Tier 1 - Hard Exclusion Rules for Banking Recruitment.

Immediately disqualifies candidates based on:
1. Regulatory/compliance red flag keywords
2. Simulated OFAC/sanctions screening
3. Competitor conflict detection
4. Structural anomalies (template copy-paste, missing critical info)
"""

from __future__ import annotations
import re
from dataclasses import dataclass
from loguru import logger

from scraper.extractors.data_models import LinkedInProfile


@dataclass
class HardExcludeFlag:
    flag_type: str
    severity: str  # "disqualifying" or "high"
    description: str
    is_auto_reject: bool = False  # if True, automatic rejection regardless of other scores


# Keywords that are immediate disqualifiers in banking context
REGULATORY_VIOLATION_KEYWORDS = [
    "terminated for cause",
    "regulatory action",
    "compliance breach",
    "license revoked",
    "suspended from practice",
    "barred from",
    "sec charged",
    "finra expelled",
    "money laundering conviction",
    "fraud conviction",
    "insider trading",
    "banned from trading",
    "disbarred",
    "expelled member",
]

# Simulated OFAC/sanctions list (would connect to real OFAC API in production)
SANCTIONS_LIST_MOCK = [
    "Nguyen Van Fraud",
    "John Doe Sanctioned",
    # In production: fetch from https://sanctionslist.ofac.treas.gov/
]

# Simulated competitor companies list
COMPETITOR_COMPANIES = [
    # For Techcombank context - major Vietnamese banking competitors
    "vpbank", "mb bank", "acb", "bidv", "vietcombank", "vietinbank",
    "hdbank", "sacombank", "tpbank", "msb", "seabank", "oceanbank",
    # International banks with direct competition
    "hsbc vietnam", "standard chartered vietnam", "citibank vietnam",
]

# Patterns for obviously fake profile signals
FAKE_PROFILE_SIGNALS = [
    r"guaranteed\s+returns",
    r"made\s+\$[\d,]+\s+in\s+\d+\s+(?:days?|weeks?|months?)",
    r"crypto\s+millionaire",
    r"forex\s+trading\s+guru",
    r"ponzi",
    r"mlm\s+(?:expert|specialist|leader)",
    r"pyramid\s+(?:scheme|program)",
]

# Structural red flags
MIN_DESCRIPTION_LENGTH_FOR_SENIOR = 50  # chars per role for senior positions
SENIOR_TITLE_KEYWORDS = ["director", "vp", "vice president", "head of", "chief", "svp"]


class HardExcludeChecker:
    """
    Checks for absolute disqualifiers before any NLP processing.
    Runs in O(n_keywords) per profile — extremely fast.
    """

    def check(self, profile: LinkedInProfile) -> list[HardExcludeFlag]:
        flags = []

        flags.extend(self._check_regulatory_violations(profile))
        flags.extend(self._check_sanctions_screening(profile))
        flags.extend(self._check_competitor_conflict(profile))
        flags.extend(self._check_fake_profile_signals(profile))
        flags.extend(self._check_structural_anomalies(profile))

        return flags

    def _profile_text(self, profile: LinkedInProfile) -> str:
        """Combine all profile text fields for keyword search."""
        parts = [
            profile.about or "",
            " ".join(e.description for e in profile.experience),
            " ".join(e.title for e in profile.experience),
            " ".join(s.name for s in profile.skills),
            " ".join(profile.certifications),
        ]
        return " ".join(parts).lower()

    def _check_regulatory_violations(self, profile: LinkedInProfile) -> list[HardExcludeFlag]:
        flags = []
        text = self._profile_text(profile)

        for keyword in REGULATORY_VIOLATION_KEYWORDS:
            if keyword.lower() in text:
                flags.append(HardExcludeFlag(
                    flag_type="regulatory_violation",
                    severity="disqualifying",
                    description=f"Profile mentions regulatory violation indicator: '{keyword}'",
                    is_auto_reject=True,
                ))
                break  # One is enough to flag

        return flags

    def _check_sanctions_screening(self, profile: LinkedInProfile) -> list[HardExcludeFlag]:
        """
        Simulates OFAC/sanctions screening.
        In production: use Levenshtein distance against OFAC SDN list + AML databases.
        """
        flags = []
        full_name_lower = profile.full_name.lower()

        for sanctioned_name in SANCTIONS_LIST_MOCK:
            if sanctioned_name.lower() in full_name_lower or full_name_lower in sanctioned_name.lower():
                flags.append(HardExcludeFlag(
                    flag_type="sanctions_match",
                    severity="disqualifying",
                    description=f"Name matches sanctions screening list: '{sanctioned_name}'",
                    is_auto_reject=True,
                ))

        return flags

    def _check_competitor_conflict(self, profile: LinkedInProfile) -> list[HardExcludeFlag]:
        """
        Flag currently employed at direct competitor.
        Note: This is informational — HR decides on non-solicitation clauses.
        """
        flags = []

        current_company = (profile.current_company or "").lower()

        for competitor in COMPETITOR_COMPANIES:
            if competitor in current_company:
                flags.append(HardExcludeFlag(
                    flag_type="competitor_conflict",
                    severity="high",
                    description=(
                        f"Currently employed at competitor: {profile.current_company}. "
                        "Requires legal/HR review for non-solicitation."
                    ),
                    is_auto_reject=False,  # HR decision, not auto-reject
                ))
                break

        return flags

    def _check_fake_profile_signals(self, profile: LinkedInProfile) -> list[HardExcludeFlag]:
        """Detect obviously fake/spam profiles."""
        flags = []
        text = self._profile_text(profile)

        for pattern in FAKE_PROFILE_SIGNALS:
            if re.search(pattern, text, re.IGNORECASE):
                flags.append(HardExcludeFlag(
                    flag_type="fake_profile_signal",
                    severity="disqualifying",
                    description=f"Profile contains suspicious content pattern: '{pattern}'",
                    is_auto_reject=True,
                ))
                break

        return flags

    def _check_structural_anomalies(self, profile: LinkedInProfile) -> list[HardExcludeFlag]:
        """Detect structural issues indicating incomplete or templated profiles."""
        flags = []

        # Identical descriptions across multiple jobs (copy-paste)
        descriptions = [e.description.strip().lower() for e in profile.experience if e.description]
        if len(descriptions) > 2:
            unique_descs = set(descriptions)
            if len(unique_descs) < len(descriptions) * 0.5:
                flags.append(HardExcludeFlag(
                    flag_type="templated_descriptions",
                    severity="high",
                    description="Multiple job descriptions appear identical — indicates template copy-paste",
                    is_auto_reject=False,
                ))

        # Senior title with no job description
        for exp in profile.experience:
            is_senior = any(kw in exp.title.lower() for kw in SENIOR_TITLE_KEYWORDS)
            if is_senior and len(exp.description) < MIN_DESCRIPTION_LENGTH_FOR_SENIOR:
                flags.append(HardExcludeFlag(
                    flag_type="unexplained_senior_role",
                    severity="high",
                    description=(
                        f"Senior role '{exp.title}' has insufficient description "
                        f"({len(exp.description)} chars)"
                    ),
                    is_auto_reject=False,
                ))
                break  # Flag once per profile

        return flags
