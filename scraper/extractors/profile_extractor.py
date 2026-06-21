"""
LinkedIn Profile Data Extractor.

Parses LinkedIn profile pages to extract the 6 required fields:
1. Full Name
2. Current Title
3. Current Company
4. Work History (with dates, duration, descriptions)
5. Skills (with endorsement counts)
6. Education

Uses CSS selectors based on LinkedIn's DOM structure (as of 2024-2025).
Falls back to multiple selectors in case of layout changes.
"""

from __future__ import annotations
import re
import asyncio
from datetime import datetime
from typing import Optional
from playwright.async_api import Page
from bs4 import BeautifulSoup
from loguru import logger

from scraper.extractors.data_models import (
    LinkedInProfile, ExperienceItem, SkillItem, EducationItem
)
from scraper.behavior.human_simulator import (
    reading_pause, scroll_page_human, think_pause
)


def _parse_duration(duration_str: str) -> float:
    """Convert LinkedIn duration string like '3 yrs 2 mos' to float years."""
    if not duration_str:
        return 0.0
    years = months = 0
    yr_match = re.search(r"(\d+)\s*yr", duration_str)
    mo_match = re.search(r"(\d+)\s*mo", duration_str)
    if yr_match:
        years = int(yr_match.group(1))
    if mo_match:
        months = int(mo_match.group(1))
    return round(years + months / 12, 2)


def _parse_date_range(date_str: str) -> tuple[Optional[str], Optional[str]]:
    """Extract start and end dates from '2020 – 2023' or 'Jan 2020 – Present'."""
    if not date_str:
        return None, None
    parts = re.split(r"[–\-—]", date_str)
    if len(parts) == 2:
        start = parts[0].strip()
        end = parts[1].strip()
        return start if start else None, end if end else None
    return None, None


class ProfileExtractor:
    """Extract structured data from a LinkedIn profile page."""

    # Selectors for key profile sections (with fallbacks for DOM changes)
    SELECTORS = {
        "name": [
            "h1.inline.t-24",
            "h1[class*='pv-top-card'] span[aria-hidden='true']",
            ".pv-top-card--list li:first-child",
            "h1",
        ],
        "title": [
            ".text-body-medium.break-words",
            "[data-generated-suggestion-target]",
            ".pv-top-card-section__headline",
            ".pv-top-card--experience-list-item",
        ],
        "company": [
            ".pv-top-card--experience-list li:first-child .pv-top-card--experience-list-item",
            "[data-field='experience_company_logo'] ~ div span",
        ],
        "skills_section": [
            "#skills",
            ".pv-skill-categories-section",
            "section[data-section='skills']",
        ],
        "experience_section": [
            "#experience",
            ".pv-profile-section.experience-section",
            "section[data-section='experience']",
        ],
        "education_section": [
            "#education",
            ".pv-profile-section.education-section",
        ],
    }

    def __init__(self, mock_mode: bool = True):
        self.mock_mode = mock_mode

    async def extract_profile(self, page: Page, profile_url: str,
                              already_navigated: bool = False) -> Optional[LinkedInProfile]:
        try:
            if not self.mock_mode and not already_navigated:
                await page.goto(profile_url, wait_until="domcontentloaded", timeout=30000)
                await think_pause(page, 1.0, 2.5)
                await reading_pause(page, 300)

            # Extract name via Playwright first — more reliable than BeautifulSoup
            # because LinkedIn uses dynamic classes. Try h1 then h2 (DOM changed ~2025).
            name = await self._extract_name_playwright(page)
            html = await page.content()
            return self._parse_html(html, profile_url, name_override=name)

        except Exception as e:
            logger.error(f"Failed to extract profile {profile_url}: {e}")
            return None

    async def _extract_name_playwright(self, page: Page) -> Optional[str]:
        """Extract name using Playwright locators — handles h1/h2 and dynamic classes."""
        # Try each selector in order of specificity
        selectors = [
            # Current LinkedIn DOM (2025) — name in h2 inside top card
            "main h2",
            # Older LinkedIn DOM — name in h1
            "h1.inline",
            "h1.t-24",
            "h1",
            # Aria-hidden span inside h1/h2 (LinkedIn sometimes wraps in span)
            "main h1 span[aria-hidden='true']",
            "main h2 span[aria-hidden='true']",
        ]
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if await loc.count() and await loc.is_visible():
                    text = (await loc.inner_text()).strip()
                    if text and 2 < len(text) < 100:
                        logger.debug(f"Name extracted via '{sel}': {text}")
                        return text
            except Exception:
                continue
        return None

    def _parse_html(self, html: str, profile_url: str,
                    name_override: Optional[str] = None) -> Optional[LinkedInProfile]:
        soup = BeautifulSoup(html, "html.parser")

        name = name_override or self._extract_name(soup)
        if not name:
            logger.warning(f"Could not extract name from {profile_url}")
            return None

        title = self._extract_title(soup)
        company = self._extract_current_company(soup)
        skills = self._extract_skills(soup)
        experience = self._extract_experience(soup)
        education = self._extract_education(soup)
        certifications = self._extract_certifications(soup)
        about = self._extract_about(soup)

        profile_id = profile_url.split("/in/")[-1].strip("/").split("?")[0] if "/in/" in profile_url else name.lower().replace(" ", "_")

        return LinkedInProfile(
            profile_id=profile_id,
            full_name=name,
            current_title=title,
            current_company=company,
            skills=skills,
            experience=experience,
            education=education,
            certifications=certifications,
            about=about,
            profile_url=profile_url,
            scraped_at=datetime.utcnow().isoformat(),
        )

    def _extract_name(self, soup: BeautifulSoup) -> Optional[str]:
        candidates = [
            soup.find("h1", class_=re.compile("t-24")),
            soup.find("h1", class_=re.compile("inline")),
            soup.find("h1"),
            # LinkedIn 2025: name moved to h2 inside top card section
            soup.find("main").find("h2") if soup.find("main") else None,
            soup.find("h2", class_=re.compile("t-24")),
            soup.find(attrs={"data-field": "name"}),
        ]
        for el in candidates:
            if el:
                text = el.get_text(strip=True)
                if text and 2 < len(text) < 100:
                    return text
        return None

    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        title_classes = ["text-body-medium", "pv-top-card-section__headline"]
        for cls in title_classes:
            el = soup.find(class_=re.compile(cls))
            if el:
                text = el.get_text(strip=True)
                if text and len(text) < 200:
                    return text
        return None

    def _extract_current_company(self, soup: BeautifulSoup) -> Optional[str]:
        exp_section = soup.find(id="experience")
        if exp_section:
            first_company = exp_section.find("span", class_=re.compile("company"))
            if first_company:
                return first_company.get_text(strip=True)
        return None

    def _extract_about(self, soup: BeautifulSoup) -> str:
        about_section = soup.find(id="about")
        if about_section:
            text = about_section.find_next("div", class_=re.compile("inline-show-more"))
            if text:
                return text.get_text(strip=True)[:1000]
        return ""

    def _extract_skills(self, soup: BeautifulSoup) -> list[SkillItem]:
        skills = []
        skills_section = soup.find(id="skills")
        if not skills_section:
            return skills

        skill_items = skills_section.find_all("li", class_=re.compile("skill"))
        for item in skill_items:
            name_el = item.find("span", class_=re.compile("name"))
            endorsement_el = item.find(class_=re.compile("endorsement"))

            if name_el:
                name = name_el.get_text(strip=True)
                endorsements = 0
                if endorsement_el:
                    num_match = re.search(r"\d+", endorsement_el.get_text())
                    if num_match:
                        endorsements = int(num_match.group())
                if name:
                    skills.append(SkillItem(name=name, endorsements=endorsements))

        return skills

    def _extract_experience(self, soup: BeautifulSoup) -> list[ExperienceItem]:
        experiences = []
        exp_section = soup.find(id="experience")
        if not exp_section:
            return experiences

        for item in exp_section.find_all("li", class_=re.compile("experience")):
            title_el = item.find(class_=re.compile("title"))
            company_el = item.find(class_=re.compile("company"))
            dates_el = item.find(class_=re.compile("date-range"))
            duration_el = item.find(class_=re.compile("duration"))
            desc_el = item.find(class_=re.compile("description"))

            title = title_el.get_text(strip=True) if title_el else ""
            company = company_el.get_text(strip=True) if company_el else ""

            if not title and not company:
                continue

            dates_text = dates_el.get_text(strip=True) if dates_el else ""
            start_date, end_date = _parse_date_range(dates_text)

            duration_text = duration_el.get_text(strip=True) if duration_el else ""
            duration_years = _parse_duration(duration_text)

            description = desc_el.get_text(strip=True)[:500] if desc_el else ""

            experiences.append(ExperienceItem(
                title=title,
                company=company,
                start_date=start_date,
                end_date=end_date,
                duration_years=duration_years,
                description=description,
            ))

        return experiences

    def _extract_education(self, soup: BeautifulSoup) -> list[EducationItem]:
        education = []
        edu_section = soup.find(id="education")
        if not edu_section:
            return education

        for item in edu_section.find_all("li", class_=re.compile("education")):
            institution_el = item.find(class_=re.compile("school"))
            degree_el = item.find(class_=re.compile("degree"))
            field_el = item.find(class_=re.compile("field"))
            dates_el = item.find(class_=re.compile("date-range"))

            institution = institution_el.get_text(strip=True) if institution_el else ""
            if not institution:
                continue

            degree = degree_el.get_text(strip=True) if degree_el else None
            field = field_el.get_text(strip=True) if field_el else None

            start_year = end_year = None
            if dates_el:
                years = re.findall(r"\d{4}", dates_el.get_text())
                if len(years) >= 2:
                    start_year, end_year = int(years[0]), int(years[1])
                elif len(years) == 1:
                    end_year = int(years[0])

            education.append(EducationItem(
                institution=institution,
                degree=degree,
                field_of_study=field,
                start_year=start_year,
                end_year=end_year,
            ))

        return education

    def _extract_certifications(self, soup: BeautifulSoup) -> list[str]:
        certs = []
        cert_section = soup.find(id="certifications")
        if not cert_section:
            return certs
        for item in cert_section.find_all("li"):
            name_el = item.find(class_=re.compile("name"))
            if name_el:
                certs.append(name_el.get_text(strip=True))
        return certs
