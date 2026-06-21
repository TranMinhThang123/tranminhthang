"""
Playwright browser setup with multi-layer anti-detection:
- playwright-stealth: disables navigator.webdriver and related signals
- WebGL/Canvas fingerprint spoofing
- Realistic User-Agent rotation (Chrome 120-130)
- headless=new mode (Chrome 112+) — less detectable than classic headless
"""

from __future__ import annotations
import os
import random
import json
from typing import Optional
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright
from loguru import logger


CHROME_VERSIONS = list(range(120, 131))
OS_PROFILES = [
    ("Windows NT 10.0; Win64; x64", "Windows"),
    ("Windows NT 11.0; Win64; x64", "Windows"),
    ("Macintosh; Intel Mac OS X 14_0", "macOS"),
    ("Macintosh; Intel Mac OS X 13_5", "macOS"),
    ("X11; Linux x86_64", "Linux"),
]

STEALTH_SCRIPT = """
() => {
    // 1. Remove webdriver property
    Object.defineProperty(navigator, 'webdriver', {
        get: () => undefined,
        configurable: true
    });

    // 2. Restore chrome object (missing in pure headless)
    if (!window.chrome) {
        window.chrome = {
            runtime: {},
            loadTimes: function() {},
            csi: function() {},
            app: {}
        };
    }

    // 3. Fix navigator.plugins (empty in headless)
    Object.defineProperty(navigator, 'plugins', {
        get: () => {
            return [
                { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer' },
                { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai' },
                { name: 'Native Client', filename: 'internal-nacl-plugin' }
            ];
        },
        configurable: true
    });

    // 4. Fix navigator.languages
    Object.defineProperty(navigator, 'languages', {
        get: () => ['en-US', 'en'],
        configurable: true
    });

    // 5. Spoof WebGL renderer to avoid GPU fingerprinting
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
        if (parameter === 37445) return 'Intel Inc.';       // UNMASKED_VENDOR_WEBGL
        if (parameter === 37446) return 'Intel Iris OpenGL Engine';  // UNMASKED_RENDERER_WEBGL
        return getParameter.apply(this, arguments);
    };

    // 6. Add canvas noise to prevent fingerprinting
    const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function(type) {
        const result = origToDataURL.apply(this, arguments);
        // Add tiny imperceptible noise
        return result.replace(/.$/, Math.floor(Math.random() * 10).toString());
    };

    // 7. Permissions API (headless returns different values)
    const origQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) => (
        parameters.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : origQuery(parameters)
    );
}
"""


def generate_user_agent(os_profile: Optional[tuple] = None) -> str:
    if os_profile is None:
        os_profile = random.choice(OS_PROFILES)

    os_str, _ = os_profile
    chrome_major = random.choice(CHROME_VERSIONS)
    chrome_full = f"{chrome_major}.0.{random.randint(6000, 7000)}.{random.randint(100, 200)}"

    return (
        f"Mozilla/5.0 ({os_str}) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{chrome_full} Safari/537.36"
    )


def generate_viewport() -> dict:
    viewports = [
        {"width": 1920, "height": 1080},
        {"width": 1440, "height": 900},
        {"width": 1366, "height": 768},
        {"width": 1536, "height": 864},
        {"width": 2560, "height": 1440},
    ]
    return random.choice(viewports)


class StealthBrowser:
    """
    Playwright browser with full anti-detection stack.
    Supports both live mode (real LinkedIn) and mock mode (for testing/demo).
    """

    def __init__(
        self,
        headless: bool = True,
        proxy: Optional[dict] = None,
        user_data_dir: Optional[str] = None,
    ):
        self.headless = headless
        self.proxy = proxy
        self.user_data_dir = user_data_dir
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None

    async def __aenter__(self) -> "StealthBrowser":
        await self.launch()
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def launch(self):
        self._playwright = await async_playwright().start()

        launch_args = [
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
            "--disable-web-security",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            f"--window-size={generate_viewport()['width']},{generate_viewport()['height']}",
        ]

        launch_kwargs = {
            "headless": self.headless,
            "args": launch_args,
        }

        if self.user_data_dir:
            # Persistent context — stores full browser state between runs.
            # IMPORTANT: UA and viewport must stay identical across runs.
            # LinkedIn ties the session cookie to the device fingerprint (UA + viewport).
            # A different UA on the next launch looks like a new device → re-auth required.
            profile_config_path = os.path.join(self.user_data_dir, ".browser_config.json")
            if os.path.exists(profile_config_path):
                with open(profile_config_path) as f:
                    saved = json.load(f)
                ua = saved["user_agent"]
                vp = saved["viewport"]
                logger.info(f"Loaded saved UA from profile config: {ua[:60]}...")
            else:
                ua = generate_user_agent()
                vp = generate_viewport()
                with open(profile_config_path, "w") as f:
                    json.dump({"user_agent": ua, "viewport": vp}, f)
                logger.info(f"New profile — saved UA to config: {ua[:60]}...")

            ctx_kwargs = {**launch_kwargs}
            if self.proxy:
                ctx_kwargs["proxy"] = self.proxy
            self._browser = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=self.user_data_dir,
                viewport=vp,
                user_agent=ua,
                locale="en-US",
                timezone_id="America/New_York",
                **ctx_kwargs,
            )
            self._context = self._browser
        else:
            self._browser = await self._playwright.chromium.launch(**launch_kwargs)

            context_kwargs = {
                "viewport": generate_viewport(),
                "user_agent": generate_user_agent(),
                "locale": "en-US",
                "timezone_id": "America/New_York",
                "permissions": ["geolocation"],
                "extra_http_headers": {
                    "Accept-Language": "en-US,en;q=0.9",
                    "Accept-Encoding": "gzip, deflate, br",
                    "DNT": "1",
                },
            }
            if self.proxy:
                context_kwargs["proxy"] = self.proxy

            self._context = await self._browser.new_context(**context_kwargs)

        # Inject stealth script on every new page
        await self._context.add_init_script(STEALTH_SCRIPT)

        logger.info(f"Browser launched (headless={self.headless}, proxy={'yes' if self.proxy else 'no'})")

    async def new_page(self) -> Page:
        if self._context is None:
            raise RuntimeError("Browser not launched. Use as async context manager.")
        page = await self._context.new_page()
        return page

    async def close(self):
        if self._context:
            await self._context.close()
        if self._browser and self._browser != self._context:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        logger.info("Browser closed")

    async def save_cookies(self, path: str):
        if self._context:
            cookies = await self._context.cookies()
            with open(path, "w") as f:
                json.dump(cookies, f)
            logger.info(f"Saved {len(cookies)} cookies to {path}")

    async def load_cookies(self, path: str):
        try:
            with open(path) as f:
                raw = json.load(f)

            # Normalize Chrome/Cookie-Editor export format → Playwright format
            SAME_SITE_MAP = {"no_restriction": "None", "lax": "Lax", "strict": "Strict"}
            cookies = []
            for c in raw:
                cookie = {
                    "name":     c["name"],
                    "value":    c["value"],
                    "domain":   c["domain"],
                    "path":     c.get("path", "/"),
                    "httpOnly": c.get("httpOnly", False),
                    "secure":   c.get("secure", False),
                    "sameSite": SAME_SITE_MAP.get(str(c.get("sameSite", "")).lower(), "None"),
                }
                # expirationDate (Chrome ext) or expires (Playwright)
                exp = c.get("expirationDate") or c.get("expires")
                if exp:
                    cookie["expires"] = int(exp)
                cookies.append(cookie)

            if self._context:
                await self._context.add_cookies(cookies)
            logger.info(f"Loaded {len(cookies)} cookies from {path}")
        except FileNotFoundError:
            logger.warning(f"Cookie file not found: {path}")
