"""
Main scraping orchestration pipeline.

Coordinates all layers:
1. Browser (stealth Playwright)
2. Proxy rotation (geographic clustering)
3. Human behavior simulation (delays, scrolling, mouse)
4. Session management (breaks, rotation, health monitoring)
5. Profile data extraction
6. Data pipeline (validation, storage)
"""

from __future__ import annotations
import asyncio
import json
import math
import os
import random
import time
from datetime import datetime
from typing import Optional, Callable, Awaitable
from loguru import logger

from scraper.core.browser import StealthBrowser
from scraper.core.proxy_manager import ProxyManager
from scraper.behavior.human_simulator import SessionPlanner, think_pause, scroll_page_human
from scraper.extractors.profile_extractor import ProfileExtractor
from scraper.extractors.data_models import LinkedInProfile, SearchResult


LINKEDIN_LOGIN_URL = "https://www.linkedin.com/login"
LINKEDIN_SEARCH_URL = "https://www.linkedin.com/search/results/people/"


class ScraperStatus:
    """Track scraper health metrics."""

    def __init__(self):
        self.total_attempted = 0
        self.total_success = 0
        self.total_blocked = 0
        self.total_sessions = 0
        self.current_session_views = 0

    @property
    def success_rate(self) -> float:
        if self.total_attempted == 0:
            return 1.0
        return self.total_success / self.total_attempted

    def record_attempt(self, success: bool):
        self.total_attempted += 1
        if success:
            self.total_success += 1
        else:
            self.total_blocked += 1


class LinkedInScraper:
    """
    Production-grade LinkedIn scraper with full anti-detection stack.

    Parameters:
        keywords: list of search keywords (e.g., ["Data Scientist", "Risk Manager"])
        max_profiles: max profiles to scrape per keyword
        mock_mode: if True, uses mock data instead of real LinkedIn (for demo/testing)
        email/password: LinkedIn credentials (used in live mode)
        proxy_list: list of proxy configs (used in live mode)
        chrome_profile_dir: path to real Chrome profile dir — bypasses all bot detection
        otp_getter: async callback() → str that returns OTP code when checkpoint is hit
    """

    def __init__(
        self,
        keywords: list[str],
        max_profiles: int = 20,
        mock_mode: bool = True,
        email: Optional[str] = None,
        password: Optional[str] = None,
        proxy_list: Optional[list[dict]] = None,
        on_profile_scraped: Optional[Callable[[LinkedInProfile], Awaitable[None]]] = None,
        chrome_profile_dir: Optional[str] = None,
        otp_getter: Optional[Callable[[], Awaitable[str]]] = None,
    ):
        self.keywords = keywords
        self.max_profiles = max_profiles
        self.mock_mode = mock_mode
        self.email = email or os.getenv("LINKEDIN_EMAIL", "")
        self.password = password or os.getenv("LINKEDIN_PASSWORD", "")
        self.on_profile_scraped = on_profile_scraped
        self.chrome_profile_dir = chrome_profile_dir
        self.otp_getter = otp_getter

        self.proxy_manager = ProxyManager(proxy_list=proxy_list, mock_mode=mock_mode)
        self.extractor = ProfileExtractor(mock_mode=mock_mode)
        self.status = ScraperStatus()
        self._results: list[LinkedInProfile] = []

    async def run(self) -> list[SearchResult]:
        """Run scraping for all keywords."""
        results = []

        for keyword in self.keywords:
            logger.info(f"Starting scrape for keyword: '{keyword}'")
            result = await self._scrape_keyword(keyword)
            results.append(result)
            logger.info(
                f"Completed '{keyword}': {len(result.profiles)} profiles, "
                f"success rate={self.status.success_rate:.1%}"
            )
            self._save_profiles(keyword, result.profiles)

            # Inter-keyword delay
            if keyword != self.keywords[-1]:
                await asyncio.sleep(random.uniform(20, 45))

        return results

    def _save_profiles(self, keyword: str, profiles: list) -> None:
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        output_dir = os.path.join(project_root, "output")
        os.makedirs(output_dir, exist_ok=True)

        slug = keyword.lower().replace(" ", "_")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(output_dir, f"profiles_{slug}_{ts}.json")

        with open(path, "w", encoding="utf-8") as f:
            json.dump([p.dict() for p in profiles], f, ensure_ascii=False, indent=2, default=str)

        logger.info(f"Saved {len(profiles)} profiles → {path}")

    async def _scrape_keyword(self, keyword: str) -> SearchResult:
        if self.mock_mode:
            return await self._mock_scrape_keyword(keyword)

        planner = SessionPlanner(max_profiles_per_session=30)
        profiles: list[LinkedInProfile] = []

        # Each LinkedIn account gets its own persistent browser profile.
        # First run may need OTP; subsequent runs reuse saved browser state automatically.
        email_slug = self.email.split("@")[0] if self.email else "default"
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        self._bot_profile_dir = os.path.abspath(
            self.chrome_profile_dir or os.path.join(project_root, f".bot_profile_{email_slug}")
        )
        os.makedirs(self._bot_profile_dir, exist_ok=True)
        logger.info(f"Using bot profile: {self._bot_profile_dir}")

        async with StealthBrowser(
            headless=False,
            proxy=self.proxy_manager.get_playwright_proxy(),
            user_data_dir=self._bot_profile_dir,
        ) as browser:
            page = await browser.new_page()

            # Build search URL first — _login navigates there directly (cookie-first)
            search_url = f"{LINKEDIN_SEARCH_URL}?keywords={keyword.replace(' ', '%20')}"
            logged_in = await self._login(page, browser, search_url)
            if not logged_in:
                logger.error("Login failed, aborting scrape")
                return SearchResult(query=keyword, keyword=keyword)

            # After _login we're already on the search page (or were redirected back to it
            # after credential login). Just wait for React to finish rendering.
            if "linkedin.com/login" not in page.url and "search" not in page.url:
                # After credential login we land on feed — navigate to search
                await page.goto(search_url, wait_until="load", timeout=40000)
            await asyncio.sleep(random.uniform(20, 35))  # DEBUG: 60s to inspect DOM manually
            logger.info(f"Search page loaded: {page.url}")

            # Extra wait + scroll to trigger lazy-load of result cards
            await think_pause(page, 2, 4)

            profile_urls = await self._collect_profile_urls(page, keyword)
            logger.info(f"Found {len(profile_urls)} profile URLs for '{keyword}'")

            for url in profile_urls[:self.max_profiles]:
                if planner.should_end_session():
                    await planner.take_break("session_limit_reached")
                    planner = SessionPlanner(max_profiles_per_session=15)
                elif planner.should_take_break():
                    await planner.take_break("scheduled_interval")

                # Check proxy rotation
                self.proxy_manager.record_view()

                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    await think_pause(page, 4.0, 7.0)
                    await scroll_page_human(page, "down", random.randint(600, 1200))
                    await think_pause(page, 3.0, 5.0)

                    t0 = time.monotonic()
                    profile = await self.extractor.extract_profile(page, url, already_navigated=True)

                    # Simulate human interactions — reduces detection risk so we can
                    # use shorter inter-profile delays
                    await self._simulate_profile_interactions(page, url)
                    elapsed = round(time.monotonic() - t0, 1)
                    logger.info(f"Extraction and simulation: {elapsed}s — {profile.full_name if profile else 'N/A'}")

                    if profile:
                        profiles.append(profile)
                        self.status.record_attempt(True)
                        self.proxy_manager.mark_current_success()
                        planner.record_profile_view()

                        if self.on_profile_scraped:
                            await self.on_profile_scraped(profile, elapsed)
                    else:
                        self.status.record_attempt(False)

                except Exception as e:
                    logger.warning(f"Error scraping {url}: {e}")
                    self.status.record_attempt(False)
                    if "429" in str(e) or "blocked" in str(e).lower():
                        self.proxy_manager.mark_current_failure()

                await planner.inter_profile_delay()

        return SearchResult(
            query=keyword,
            keyword=keyword,
            profiles=profiles,
            total_found=len(profile_urls),
            pages_scraped=1,
        )

    def _is_logged_in(self, url: str) -> bool:
        """True only when the final URL is the actual feed/home page, not a redirect."""
        from urllib.parse import urlparse
        parsed = urlparse(url)
        path = parsed.path.rstrip("/")
        # Logged-in paths: /feed, /feed/..., /mynetwork, /jobs, /messaging
        LOGGED_IN_PATHS = ("/feed", "/mynetwork", "/jobs", "/messaging", "/home")
        return any(path == p or path.startswith(p + "/") for p in LOGGED_IN_PATHS)

    async def _login(self, page, browser: StealthBrowser, search_url: str) -> bool:
        """
        Auth using persistent bot profile + cookie seed.

        The bot profile (stored in .bot_profile_<email>/) persists full browser
        state between runs: cookies, localStorage, IndexedDB. LinkedIn treats it
        like a returning user — no OTP after the first verified session.

        First run  → fresh profile → seed cookies from file → may get OTP once
        Next runs  → profile has verified state → skip seed → no OTP ever again
        """
        try:
            cookie_path = f".cookies_{self.email.split('@')[0]}.json"

            # Only seed cookies on first run (when profile has no saved session yet).
            # On subsequent runs, loading the old cookie file would OVERWRITE the
            # newer verified session saved after OTP, breaking the "only once" guarantee.
            # Playwright stores profile data in Default/ subdirectory (Chrome user data layout)
            profile_default = os.path.join(self._bot_profile_dir, "Default")
            profile_has_session = (
                os.path.exists(os.path.join(profile_default, "Cookies")) or
                os.path.exists(os.path.join(profile_default, "Preferences"))
            )
            if not profile_has_session:
                await browser.load_cookies(cookie_path)
                logger.info("Fresh bot profile — seeded with saved cookies")
            else:
                logger.info("Existing bot profile — using saved session from Default/Cookies")

            logger.info(f"Navigating directly to search URL: {search_url}")
            await page.goto(search_url, wait_until="load", timeout=40000)
            await asyncio.sleep(3)  # wait for JS auth-check to complete

            current_url = page.url
            logger.info(f"URL after navigation: {current_url}")

            # LinkedIn sometimes keeps search URL but overlays a login gate in the DOM
            auth_gated = await page.locator(
                '.authwall-join-form, .join-form, [data-test-modal-id="pd-login-modal"], '
                'form[action*="login"], .base-sign-in-modal'
            ).count() > 0

            if auth_gated:
                logger.warning("LinkedIn auth gate detected on search page (cookie not recognized)")
            elif "linkedin.com/login" not in current_url and "checkpoint" not in current_url:
                logger.info("Session valid — no login required")
                return True

            if "checkpoint" in current_url or "challenge" in current_url:
                logger.warning("LinkedIn requires OTP verification")
                if self.otp_getter:
                    success = await self._handle_otp(page)
                    if success:
                        # Navigate to search after OTP success
                        await page.goto(search_url, wait_until="load", timeout=40000)
                        await asyncio.sleep(2)
                    return success
                logger.error("No otp_getter — cannot complete OTP. Profile will need manual verification.")
                return False

            # Redirected to login page or auth gate — attempt credential login
            logger.info("Not authenticated, attempting credential login")
            return await self._credential_login(page, search_url)

        except Exception as e:
            logger.error(f"Login error: {e}")
            return False

    async def _credential_login(self, page, search_url: str = "") -> bool:
        """Credential login — only called when session cookie has fully expired."""
        try:
            await page.goto(LINKEDIN_LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            await think_pause(page, 1, 2)

            email_field = page.locator('input[autocomplete="username webauthn"]')
            await email_field.wait_for(state="visible", timeout=10000)
            await email_field.click()
            await email_field.fill(self.email)
            logger.info(f"Filled email: {self.email}")

            await think_pause(page, 0.5, 1.2)

            # Tab from email → password to avoid unstable password field selectors
            await page.keyboard.press("Tab")
            await asyncio.sleep(0.4)
            await page.keyboard.type(self.password)
            logger.info("Filled password")

            await think_pause(page, 0.8, 1.5)
            await page.get_by_role("button", name="Sign in", exact=True).click()
            await asyncio.sleep(4)

            logger.info(f"After submit, URL: {page.url}")

            if "checkpoint" in page.url or "challenge" in page.url:
                logger.warning("OTP required after credential login")
                if self.otp_getter:
                    success = await self._handle_otp(page)
                    if success and search_url:
                        await page.goto(search_url, wait_until="load", timeout=40000)
                        await asyncio.sleep(2)
                    return success
                logger.error("No otp_getter — cannot complete OTP")
                return False

            if self._is_logged_in(page.url):
                logger.info("Credential login successful")
                if search_url:
                    await page.goto(search_url, wait_until="load", timeout=40000)
                    await asyncio.sleep(2)
                return True

            logger.error(f"Credential login failed, URL: {page.url}")
            return False

        except Exception as e:
            logger.error(f"Credential login error: {e}")
            return False

    async def _handle_otp(self, page) -> bool:
        """Wait for OTP code from otp_getter, fill it in, and submit.

        After success, the persistent bot profile automatically retains the verified
        session — no manual cookie saving needed, and no OTP on subsequent runs.
        """
        try:
            logger.info("Waiting for OTP code from user...")
            code = await self.otp_getter()  # blocks until user submits code via API
            if not code:
                logger.error("OTP getter returned empty code")
                return False

            # LinkedIn OTP input — try multiple selectors
            otp_field = page.locator(
                'input[name="pin"], input[autocomplete="one-time-code"], '
                'input[id*="pin"], input[id*="otp"], input[type="number"]'
            ).first
            await otp_field.wait_for(state="visible", timeout=10000)
            await otp_field.fill(code.strip())
            await asyncio.sleep(0.5)

            submit_btn = page.locator(
                'button[type="submit"], button[data-litms-control-urn*="verify"], '
                'button:has-text("Submit"), button:has-text("Verify")'
            ).first
            await submit_btn.click()
            await asyncio.sleep(4)

            logger.info(f"After OTP submit, URL: {page.url}")
            if self._is_logged_in(page.url) or "search" in page.url or "feed" in page.url:
                # Persistent profile saved this verified state — future runs won't need OTP
                logger.info("OTP verified — bot profile now trusted, no OTP on next runs")
                return True

            logger.error(f"OTP verification failed, URL: {page.url}")
            return False

        except Exception as e:
            logger.error(f"OTP handling error: {e}")
            return False

    async def _collect_profile_urls(self, page, keyword: str) -> list[str]:
        urls = []
        max_pages = max(1, math.ceil(self.max_profiles / 10))
        logger.debug(f"Search: max_pages={max_pages} (ceil({self.max_profiles}/10))")
        kw_encoded = keyword.replace(" ", "%20")

        for page_num in range(1, max_pages + 1):
            # URL-based pagination — more reliable than clicking Next button
            page_url = (
                f"{LINKEDIN_SEARCH_URL}?keywords={kw_encoded}&page={page_num}"
                if page_num > 1
                else page.url  # already on page 1 from login flow
            )
            if page_num > 1:
                await page.goto(page_url, wait_until="load", timeout=40000)
                await asyncio.sleep(random.uniform(20, 35))  # debug: 60s wait for React render

            # Scroll to trigger lazy-load of result cards
            for i in range(1, 3):
                delay = random.uniform(13, 26)
                logger.debug(f"Search page scroll {i}/2 — waiting {delay:.1f}s")
                await scroll_page_human(page, "down", 1500)
                await asyncio.sleep(delay)

            # --- DEBUG: log all hrefs on page to see what LinkedIn is serving ---
            all_hrefs = await page.evaluate(
                "() => Array.from(document.querySelectorAll('a[href]')).map(a=>a.href).slice(0,60)"
            )
            logger.debug(f"[DEBUG] All hrefs on page ({len(all_hrefs)}): {all_hrefs}")

            page_urls = []

            # Strategy 1: direct /in/ links (classic LinkedIn DOM)
            direct_links = await page.evaluate("""
                () => Array.from(document.querySelectorAll('a[href]'))
                    .map(a => a.href)
                    .filter(h => /linkedin\\.com\\/in\\/[^?#/]+/.test(h))
            """)
            for href in direct_links:
                clean_url = href.split("?")[0].rstrip("/") + "/"
                if clean_url not in urls:
                    urls.append(clean_url)
                    page_urls.append(clean_url)

            # Strategy 2: extract member URNs from componentkey attributes.
            # New LinkedIn DOM wraps cards in <a> pointing to search URLs but
            # embeds the profile ID in componentkey="SearchResultssnippet_ACo..."
            if not page_urls:
                member_ids = await page.evaluate("""
                    () => {
                        const ids = [];
                        document.querySelectorAll('[componentkey]').forEach(el => {
                            const ck = el.getAttribute('componentkey') || '';
                            const m = ck.match(/SearchResultssnippet_(ACo[A-Za-z0-9+/=_-]+)/);
                            if (m) ids.push(m[1]);
                        });
                        return [...new Set(ids)];
                    }
                """)
                logger.debug(f"[DEBUG] componentkey member IDs found: {member_ids}")
                for mid in member_ids:
                    profile_url = f"https://www.linkedin.com/in/{mid}/"
                    if profile_url not in urls:
                        urls.append(profile_url)
                        page_urls.append(profile_url)

            logger.info(f"Page {page_num}: found {len(page_urls)} new profile URLs (total {len(urls)})")

            # Stop if no results on this page
            if not page_urls:
                logger.info(f"No results on page {page_num}, stopping pagination")
                break

            # Check if this is the last page before navigating further
            if await self._is_last_search_page(page):
                logger.info(f"Page {page_num} is the last page, stopping pagination")
                break

        return urls

    async def _simulate_profile_interactions(self, page, profile_url: str) -> None:
        """Simulate realistic human browsing actions on a LinkedIn profile."""
        logger.debug("Human simulation: starting interactions")
        try:
            # Profile page was just (re)loaded — scroll down to lazy-load sections
            # before any interaction tries to find buttons/links.
            for i in range(1, 4):
                delay = random.uniform(12, 24)
                logger.debug(f"Human simulation: pre-scroll {i}/3 — waiting {delay:.1f}s")
                await scroll_page_human(page, "down", 1500)
                await asyncio.sleep(delay)

            await self._interact_activity(page, profile_url)
            await self._interact_experience(page, profile_url)
            await self._interact_more_profiles(page, profile_url)
            await self._interact_feed_visit(page)
        except Exception as e:
            logger.debug(f"Human simulation error (non-fatal): {e}")
            try:
                if page.url != profile_url:
                    await page.goto(profile_url, wait_until="domcontentloaded", timeout=20000)
            except Exception:
                pass
        logger.debug("Human simulation: done")

    async def _interact_activity(self, page, profile_url: str) -> None:
        """60% chance: click Show all posts OR Show all comments, scroll, go back."""
        roll = random.random()
        if roll > 0.60:
            logger.debug(f"Human simulation [activity]: skipped (roll={roll:.2f} > 0.60)")
            return
        logger.debug("Human simulation [activity]: starting — looking for posts/comments button")
        try:
            btn = None
            found_label = None
            for label in ('Show all posts', 'Show all comments'):
                loc = page.locator(f'a[aria-label="{label}"]').first
                if await loc.count() > 0:
                    btn = loc
                    found_label = label
                    break
            if btn is None:
                logger.debug("Human simulation [activity]: button not found, skipping")
                return

            logger.debug(f"Human simulation [activity]: clicking '{found_label}'")
            await btn.scroll_into_view_if_needed()
            delay = random.uniform(10.8, 22.0)
            logger.debug(f"Human simulation [activity]: pre-click delay {delay:.1f}s")
            await asyncio.sleep(delay)
            await btn.click()
            await page.wait_for_load_state("domcontentloaded", timeout=15000)
            delay = random.uniform(11.5, 23.5)
            logger.debug(f"Human simulation [activity]: reading delay {delay:.1f}s")
            await asyncio.sleep(delay)
            n_scroll = random.randint(1, 3)
            for i in range(1, n_scroll + 1):
                scroll_px = random.randint(400, 900)
                logger.debug(f"Human simulation [activity]: scroll {i}/{n_scroll} — {scroll_px}px")
                await scroll_page_human(page, "down", scroll_px)
                delay = random.uniform(16.0, 27.5)
                logger.debug(f"Human simulation [activity]: post-scroll delay {delay:.1f}s")
                await asyncio.sleep(delay)
            logger.debug("Human simulation [activity]: done")
        except Exception as e:
            logger.debug(f"Human simulation [activity]: error — {e}")
        finally:
            if page.url != profile_url:
                logger.debug("Human simulation [activity]: returning to profile")
                await page.goto(profile_url, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(random.uniform(11.0, 22.0))

    async def _interact_experience(self, page, profile_url: str) -> None:
        """50% chance: click a random company link from experience section, go back."""
        roll = random.random()
        if roll > 0.50:
            logger.debug(f"Human simulation [experience]: skipped (roll={roll:.2f} > 0.50)")
            return
        logger.debug("Human simulation [experience]: starting — scrolling to load experience section")
        try:
            scroll_px = random.randint(1500, 2500)
            logger.debug(f"Human simulation [experience]: scrolling {scroll_px}px to reveal section")
            await scroll_page_human(page, "down", scroll_px)
            delay = random.uniform(12, 23)
            logger.debug(f"Human simulation [experience]: load delay {delay:.1f}s")
            await asyncio.sleep(delay)

            company_links = page.locator(
                '[componentkey^="entity-collection-item"] a[href*="/company/"]'
            )
            count = await company_links.count()
            if count == 0:
                logger.debug("Human simulation [experience]: no company links found, skipping")
                return

            idx = random.randint(0, count - 1)
            logger.debug(f"Human simulation [experience]: clicking company link {idx + 1}/{count}")
            target = company_links.nth(idx)
            await target.scroll_into_view_if_needed()
            delay = random.uniform(10.8, 21.8)
            logger.debug(f"Human simulation [experience]: pre-click delay {delay:.1f}s")
            await asyncio.sleep(delay)
            await target.click()
            await page.wait_for_load_state("domcontentloaded", timeout=15000)
            delay = random.uniform(11.5, 23.5)
            logger.debug(f"Human simulation [experience]: reading company page {delay:.1f}s")
            await asyncio.sleep(delay)
            n_scroll = random.randint(1, 3)
            for i in range(1, n_scroll + 1):
                scroll_px = random.randint(300, 700)
                logger.debug(f"Human simulation [experience]: scroll {i}/{n_scroll} — {scroll_px}px on company page")
                await scroll_page_human(page, "down", scroll_px)
                delay = random.uniform(16.0, 27.0)
                logger.debug(f"Human simulation [experience]: post-scroll delay {delay:.1f}s")
                await asyncio.sleep(delay)
            logger.debug("Human simulation [experience]: done")
        except Exception as e:
            logger.debug(f"Human simulation [experience]: error — {e}")
        finally:
            if page.url != profile_url:
                logger.debug("Human simulation [experience]: returning to profile")
                await page.goto(profile_url, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(random.uniform(11.0, 22.0))

    async def _interact_more_profiles(self, page, profile_url: str) -> None:
        """40% chance: click Show all on 'More profiles for you', scroll, go back."""
        roll = random.random()
        if roll > 0.40:
            logger.debug(f"Human simulation [more-profiles]: skipped (roll={roll:.2f} > 0.40)")
            return
        logger.debug("Human simulation [more-profiles]: starting — looking for 'more profiles' button")
        try:
            btn = page.locator('a[aria-label="Show all more profiles for you"]').first
            if await btn.count() == 0:
                logger.debug("Human simulation [more-profiles]: button not found, skipping")
                return

            logger.debug("Human simulation [more-profiles]: clicking 'Show all more profiles for you'")
            await btn.scroll_into_view_if_needed()
            delay = random.uniform(10.8, 22.0)
            logger.debug(f"Human simulation [more-profiles]: pre-click delay {delay:.1f}s")
            await asyncio.sleep(delay)
            await btn.click()
            await page.wait_for_load_state("domcontentloaded", timeout=15000)
            delay = random.uniform(11.5, 23.0)
            logger.debug(f"Human simulation [more-profiles]: reading delay {delay:.1f}s")
            await asyncio.sleep(delay)
            n_scroll = random.randint(1, 3)
            for i in range(1, n_scroll + 1):
                scroll_px = random.randint(400, 800)
                logger.debug(f"Human simulation [more-profiles]: scroll {i}/{n_scroll} — {scroll_px}px")
                await scroll_page_human(page, "down", scroll_px)
                delay = random.uniform(16.0, 27.0)
                logger.debug(f"Human simulation [more-profiles]: post-scroll delay {delay:.1f}s")
                await asyncio.sleep(delay)
            logger.debug("Human simulation [more-profiles]: done")
        except Exception as e:
            logger.debug(f"Human simulation [more-profiles]: error — {e}")
        finally:
            if page.url != profile_url:
                logger.debug("Human simulation [more-profiles]: returning to profile")
                await page.goto(profile_url, wait_until="domcontentloaded", timeout=20000)
                await think_pause(page, 1.0, 2.0)

    async def _interact_feed_visit(self, page) -> None:
        """40% chance: visit LinkedIn feed and scroll 5–20 times between profiles."""
        roll = random.random()
        if roll > 0.7:
            logger.debug(f"Human simulation [feed]: skipped (roll={roll:.2f} > 0.40)")
            return
        n_scroll = random.randint(5, 20)
        logger.debug(f"Human simulation [feed]: navigating to feed, will scroll {n_scroll} times")
        try:
            await page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(random.uniform(12.0, 24.0))
            for i in range(1, n_scroll + 1):
                scroll_px = random.randint(300, 800)
                await scroll_page_human(page, "down", scroll_px)
                delay = random.uniform(16.0, 30.0)
                logger.debug(f"Human simulation [feed]: scroll {i}/{n_scroll} — {scroll_px}px, waiting {delay:.1f}s")
                await asyncio.sleep(delay)
            logger.debug("Human simulation [feed]: done")
        except Exception as e:
            logger.debug(f"Human simulation [feed]: error (non-fatal): {e}")

    async def _is_last_search_page(self, page) -> bool:
        """Return True when there is no Next button — meaning this is the last page."""
        try:
            has_next = await page.locator('span:has-text("Next")').count() > 0
            logger.debug(f"Pagination: has_next={has_next}")
            return not has_next
        except Exception:
            return False

    async def _mock_scrape_keyword(self, keyword: str) -> SearchResult:
        """Return mock data for testing without real LinkedIn access."""
        from evaluation.mock_data.profiles import generate_mock_profiles
        profiles = generate_mock_profiles(keyword, count=self.max_profiles)
        logger.info(f"[MOCK] Generated {len(profiles)} profiles for '{keyword}'")
        return SearchResult(
            query=keyword,
            keyword=keyword,
            profiles=profiles,
            total_found=len(profiles),
            pages_scraped=0,
        )
