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
import random
from datetime import datetime
from typing import Optional
from playwright.async_api import Page
from bs4 import BeautifulSoup
from loguru import logger


_DATE_RE = re.compile(r'\b\d{4}\b')
_MONTH_RE = re.compile(r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b', re.I)
_EMPLOYMENT_TYPES = frozenset({
    "Full-time", "Part-time", "Self-employed", "Freelance",
    "Contract", "Internship", "Temporary",
})
_LOCATION_KEYWORDS = frozenset({
    "Remote", "On-site", "Hybrid", "Region", "Area",
    "Vietnam", "Hanoi", "City", "Province", "Ho Chi Minh",
})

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

            # Extract top-card fields first (always visible, no scroll needed).
            name = await self._extract_name_playwright(page)
            title = await self._extract_title_playwright(page)
            location = await self._extract_location_playwright(page)

            # LinkedIn lazy-renders sections only when scrolled into view.
            # Use real mouse-wheel events so IntersectionObserver fires correctly.
            logger.debug("Scrolling page to trigger lazy-load of all sections...")
            for _ in range(6):
                await scroll_page_human(page, "down", 3000)
                await asyncio.sleep(random.uniform(4, 6))
            await page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(1.5)
            logger.debug("Scroll complete — all sections should be in DOM")

            # Save profile HTML now (for company/certifications/about extraction).
            # Must happen before any navigation away from the profile page.
            profile_html = await page.content()

            # Collect all three detail URLs WHILE all sections are in DOM.
            # After navigating to a detail page, returning to the profile reloads
            # it and loses all lazy-rendered sections — so we MUST NOT navigate
            # back to the profile between sections.
            exp_href = await self._get_detail_href(page, "/details/experience/")
            skill_href = await self._get_detail_href(page, "/details/skills/")
            edu_href = await self._get_detail_href(page, "/details/education/")
            logger.debug(
                f"Detail URLs — exp={exp_href is not None}, "
                f"skills={skill_href is not None}, edu={edu_href is not None}"
            )

            # Parse sections that have no detail page inline (still on profile).
            experience = None if exp_href else await self._parse_experience_playwright(page)
            skills = None if skill_href else await self._parse_skills_playwright(page)
            education = None if edu_href else await self._parse_education_playwright(page)

            # Navigate to detail pages in sequence — no return to profile needed.
            if exp_href:
                logger.info(f"Experience: navigating to {exp_href}")
                await asyncio.sleep(random.uniform(7, 10))
                await page.goto(exp_href, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(random.uniform(2, 4))
                experience = await self._parse_experience_playwright(page)
                logger.info(f"Experience: extracted {len(experience)} items")

            if skill_href:
                logger.info(f"Skills: navigating to {skill_href}")
                await asyncio.sleep(random.uniform(7, 10))
                await page.goto(skill_href, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(random.uniform(2, 4))
                skills = await self._parse_skills_playwright(page)
                logger.info(f"Skills: extracted {len(skills)} items")

            if edu_href:
                logger.info(f"Education: navigating to {edu_href}")
                await asyncio.sleep(random.uniform(7, 10))
                await page.goto(edu_href, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(random.uniform(2, 4))
                education = await self._parse_education_playwright(page)
                logger.info(f"Education: extracted {len(education)} items")

            return self._parse_html(profile_html, profile_url,
                                    name_override=name, title_override=title,
                                    location_override=location,
                                    experience_override=experience,
                                    skills_override=skills, education_override=education)

        except Exception as e:
            logger.error(f"Failed to extract profile {profile_url}: {e}")
            return None

    async def _get_detail_href(self, page: Page, path_fragment: str) -> Optional[str]:
        """Return absolute href of the first 'Show all' link matching path_fragment, or None."""
        loc = page.locator(f'a[href*="{path_fragment}"]').first
        if await loc.count() == 0:
            return None
        href = await loc.get_attribute("href") or ""
        if href.startswith("/"):
            href = "https://www.linkedin.com" + href
        return href or None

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

    async def _extract_title_playwright(self, page: Page) -> Optional[str]:
        """Extract headline/title from the top card using structural selectors.

        LinkedIn 2025 DOM: title is the first <p> inside the info div that
        comes directly after the name h2, as a sibling not nested in a sub-div.
        """
        try:
            # Find the section that contains the name h2
            top_section = page.locator("main section").first
            # Title: first direct-child p in the div containing h2
            # Use :not() to skip the gray secondary-text paragraphs
            candidates = top_section.locator("div:has(h2) p")
            count = await candidates.count()
            for i in range(min(count, 5)):
                loc = candidates.nth(i)
                text = (await loc.inner_text()).strip()
                # Title is usually 15–250 chars; skip very short (location-like) strings
                if text and 15 < len(text) < 250:
                    logger.debug(f"Title extracted: {text[:60]}")
                    return text
        except Exception as e:
            logger.debug(f"Playwright title extraction failed: {e}")
        return None

    async def _extract_location_playwright(self, page: Page) -> Optional[str]:
        """Extract current location from the top card.

        LinkedIn 2025 DOM: location is a short <p> inside a nested sub-div
        within the top card info section (sibling to the title p's parent div).
        """
        try:
            top_section = page.locator("main section").first
            candidates = top_section.locator("div:has(h2) p")
            count = await candidates.count()
            for i in range(min(count, 8)):
                loc = candidates.nth(i)
                text = (await loc.inner_text()).strip()
                # Location is short (city/region) — typically 5–60 chars
                if text and 5 < len(text) < 60:
                    # Skip if it looks like a headline (contains | @ or is a job title)
                    if "|" in text or text.count("@") > 0:
                        continue
                    # Skip follower/connection counts
                    if any(kw in text.lower() for kw in ("follower", "connection", "contact")):
                        continue
                    logger.debug(f"Location extracted: {text}")
                    return text
        except Exception as e:
            logger.debug(f"Playwright location extraction failed: {e}")
        return None

    async def _parse_skills_playwright(self, page: Page) -> list[SkillItem]:
        """Parse skill items using the stable componentkey prefix for skill entries."""
        skills: list[SkillItem] = []
        try:
            # Skill items: componentkey="com.linkedin.sdui.profile.skill(...)"
            # Dividers: same prefix but ending with ")-divider" — they have no <p> text.
            items = page.locator('[componentkey^="com.linkedin.sdui.profile.skill("]')
            count = await items.count()
            logger.debug(f"Skills parser: found {count} raw elements with componentkey prefix")
            seen: set[str] = set()
            for i in range(count):
                try:
                    item = items.nth(i)
                    name_el = item.locator("p span").first
                    if await name_el.count() == 0:
                        logger.debug(f"Skills parser: item[{i}] has no <p><span> — likely divider, skipping")
                        continue
                    name = (await name_el.inner_text()).strip()
                    if name and name not in seen and 2 < len(name) < 100:
                        seen.add(name)
                        skills.append(SkillItem(name=name, endorsements=0))
                        logger.debug(f"Skills parser: item[{i}] → {name!r}")
                    else:
                        logger.debug(f"Skills parser: item[{i}] skipped (dup/len) → {name!r}")
                except Exception as exc:
                    logger.debug(f"Skills parser: item[{i}] exception: {exc}")
                    continue
        except Exception as e:
            logger.warning(f"Skills list parse error: {e}")
        return skills

    async def _parse_education_playwright(self, page: Page) -> list[EducationItem]:
        """Parse education items from profile page or /details/education/ page.

        Education entries are identified by a school logo link (a[href*="/school/"]
        wrapping a <figure>) as a direct child of the entry container — this works
        for both inline profile page items and detail page items wrapped in
        entity-collection-item, since the inner structure is identical.
        """
        education: list[EducationItem] = []
        try:
            items = page.locator('div:has(> a[href*="/school/"]:has(figure))')
            count = await items.count()
            logger.debug(f"Education parser: found {count} items via school-logo selector")
            for i in range(count):
                try:
                    edu = await self._parse_education_item(items.nth(i))
                    if edu:
                        education.append(edu)
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Education list parse error: {e}")
        return education

    async def _parse_education_item(self, item) -> Optional[EducationItem]:
        """Parse a single education element into an EducationItem.
        Typical layout: institution (p[0]), degree/field (p[1]), date range (p[N])."""
        all_p = item.locator("p")
        p_count = await all_p.count()
        texts: list[str] = []
        for j in range(min(p_count, 8)):
            text = (await all_p.nth(j).inner_text()).strip()
            if text and len(text) < 300 and text not in texts:
                texts.append(text)

        if not texts:
            return None

        institution = texts[0]
        degree: Optional[str] = None
        start_year: Optional[int] = None
        end_year: Optional[int] = None

        for text in texts[1:]:
            if self._is_exp_date(text):
                years = re.findall(r'\d{4}', text)
                if len(years) >= 2:
                    start_year, end_year = int(years[0]), int(years[1])
                elif years:
                    end_year = int(years[0])
            elif degree is None:
                degree = text  # second non-date p = degree or field of study

        return EducationItem(
            institution=institution,
            degree=degree,
            field_of_study=None,
            start_year=start_year,
            end_year=end_year,
        )

    async def _parse_experience_playwright(self, page: Page) -> list[ExperienceItem]:
        """Parse all experience items using componentkey attribute (present on both
        profile page and /details/experience/ page)."""
        experiences = []
        try:
            items = page.locator('[componentkey^="entity-collection-item"]')
            count = await items.count()
            for i in range(count):
                try:
                    exp = await self._parse_experience_item(items.nth(i))
                    if exp:
                        experiences.append(exp)
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Experience list parse error: {e}")
        return experiences

    async def _parse_experience_item(self, item) -> Optional[ExperienceItem]:
        """Parse a single experience item element into an ExperienceItem."""
        # Description — data-testid is stable across DOM updates
        desc_el = item.locator('[data-testid="expandable-text-box"]').first
        description = ""
        if await desc_el.count() > 0:
            description = (await desc_el.inner_text()).strip()[:600]

        # Collect all <p> texts in order; skip Skills links and description text
        all_p = item.locator("p")
        p_count = await all_p.count()
        texts: list[str] = []
        for j in range(min(p_count, 12)):
            text = (await all_p.nth(j).inner_text()).strip()
            if not text or len(text) > 300:
                continue
            if text.startswith("Skills:") or (description and text in description):
                continue
            if text not in texts:
                texts.append(text)

        if not texts:
            return None

        title = texts[0]
        company = ""
        start_date = end_date = None
        duration_years = 0.0
        job_location = ""

        for text in texts[1:]:
            if self._is_exp_date(text):
                parts = text.split(" · ")
                start_date, end_date = _parse_date_range(parts[0].strip())
                if len(parts) > 1:
                    duration_years = _parse_duration(parts[1].strip())
            elif self._is_exp_location(text):
                job_location = text.split(" · ")[0].strip()
            elif not company:
                # "Viettel AI · Full-time"  or  "Viettel AI"
                parts = [p.strip() for p in text.split(" · ")]
                company = parts[0] if parts[0] not in _EMPLOYMENT_TYPES else ""

        if not title:
            return None

        return ExperienceItem(
            title=title,
            company=company,
            start_date=start_date,
            end_date=end_date,
            duration_years=duration_years,
            description=description,
            location=job_location,
        )

    def _is_exp_date(self, text: str) -> bool:
        return bool(_DATE_RE.search(text)) and (
            " - " in text or "Present" in text or bool(_MONTH_RE.search(text))
        )

    def _is_exp_location(self, text: str) -> bool:
        return any(kw in text for kw in _LOCATION_KEYWORDS)

    def _parse_html(self, html: str, profile_url: str,
                    name_override: Optional[str] = None,
                    title_override: Optional[str] = None,
                    location_override: Optional[str] = None,
                    experience_override: Optional[list] = None,
                    skills_override: Optional[list] = None,
                    education_override: Optional[list] = None) -> Optional[LinkedInProfile]:
        soup = BeautifulSoup(html, "html.parser")

        name = name_override or self._extract_name(soup)
        if not name:
            logger.warning(f"Could not extract name from {profile_url}")
            return None

        title = title_override or self._extract_title(soup)
        location = location_override
        company = self._extract_current_company(soup)
        skills = skills_override if skills_override is not None else self._extract_skills(soup)
        experience = experience_override if experience_override is not None else self._extract_experience(soup)
        education = education_override if education_override is not None else self._extract_education(soup)
        certifications = self._extract_certifications(soup)
        about = self._extract_about(soup)

        profile_id = profile_url.split("/in/")[-1].strip("/").split("?")[0] if "/in/" in profile_url else name.lower().replace(" ", "_")

        return LinkedInProfile(
            profile_id=profile_id,
            full_name=name,
            current_title=title,
            current_company=company,
            location=location,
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
