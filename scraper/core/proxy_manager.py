"""
Proxy rotation with geographic clustering strategy.

Strategy:
- Residential proxies (60%): for profile scraping — ISP IPs that pass LinkedIn's ASN check
- Datacenter proxies (40%): for initial search phase only
- Rotation: every 30-45 minutes OR after 15-25 profile views
- Geographic clusters: 3-5 cities matching plausible recruiter locations
"""

from __future__ import annotations
import random
import time
from dataclasses import dataclass, field
from typing import Optional
from loguru import logger


@dataclass
class ProxyConfig:
    host: str
    port: int
    username: Optional[str] = None
    password: Optional[str] = None
    proxy_type: str = "residential"  # "residential" or "datacenter"
    city: Optional[str] = None
    country: str = "US"
    success_count: int = 0
    fail_count: int = 0
    last_used: float = field(default_factory=time.time)

    @property
    def playwright_proxy(self) -> dict:
        proxy = {"server": f"http://{self.host}:{self.port}"}
        if self.username and self.password:
            proxy["username"] = self.username
            proxy["password"] = self.password
        return proxy

    @property
    def success_rate(self) -> float:
        total = self.success_count + self.fail_count
        return self.success_count / total if total > 0 else 1.0

    def mark_success(self):
        self.success_count += 1
        self.last_used = time.time()

    def mark_failure(self):
        self.fail_count += 1
        self.last_used = time.time()


# Geographic clusters simulating recruiter locations
GEOGRAPHIC_CLUSTERS = [
    {"city": "New York", "timezone": "America/New_York"},
    {"city": "San Francisco", "timezone": "America/Los_Angeles"},
    {"city": "Chicago", "timezone": "America/Chicago"},
    {"city": "London", "timezone": "Europe/London"},
    {"city": "Singapore", "timezone": "Asia/Singapore"},
]


class ProxyManager:
    """
    Manages proxy rotation with health tracking and geographic clustering.
    In mock mode, returns simulated proxy configs for testing.
    """

    def __init__(self, proxy_list: Optional[list[dict]] = None, mock_mode: bool = True):
        self.mock_mode = mock_mode
        self._proxies: list[ProxyConfig] = []
        self._current_index = 0
        self._view_count = 0
        self._last_rotation = time.time()
        self._rotation_interval = random.uniform(1800, 2700)  # 30-45 min
        self._views_per_proxy = random.randint(15, 25)

        if not mock_mode and proxy_list:
            self._proxies = [
                ProxyConfig(
                    host=p["host"],
                    port=p["port"],
                    username=p.get("username"),
                    password=p.get("password"),
                    proxy_type=p.get("type", "residential"),
                    city=p.get("city"),
                    country=p.get("country", "US"),
                )
                for p in proxy_list
            ]
            logger.info(f"Initialized {len(self._proxies)} proxies ({mock_mode=})")
        elif mock_mode:
            self._init_mock_proxies()

    def _init_mock_proxies(self):
        for i, cluster in enumerate(GEOGRAPHIC_CLUSTERS):
            self._proxies.append(
                ProxyConfig(
                    host=f"proxy-{cluster['city'].lower().replace(' ', '-')}.mock.local",
                    port=8080 + i,
                    username="mock_user",
                    password="mock_pass",
                    proxy_type="residential",
                    city=cluster["city"],
                    country="US",
                )
            )
        logger.info(f"Mock mode: initialized {len(self._proxies)} simulated proxies")

    def get_current_proxy(self) -> Optional[ProxyConfig]:
        if not self._proxies:
            return None
        return self._proxies[self._current_index % len(self._proxies)]

    def should_rotate(self) -> bool:
        time_elapsed = time.time() - self._last_rotation
        return (
            time_elapsed >= self._rotation_interval
            or self._view_count >= self._views_per_proxy
        )

    def rotate(self, reason: str = "manual"):
        if not self._proxies:
            return
        old_proxy = self.get_current_proxy()
        self._current_index = (self._current_index + 1) % len(self._proxies)
        new_proxy = self.get_current_proxy()
        self._view_count = 0
        self._last_rotation = time.time()
        self._rotation_interval = random.uniform(1800, 2700)
        self._views_per_proxy = random.randint(15, 25)
        logger.info(
            f"Proxy rotated ({reason}): {old_proxy.city} → {new_proxy.city}"
            if old_proxy and new_proxy else "Proxy rotated"
        )

    def record_view(self):
        self._view_count += 1
        if self.should_rotate():
            self.rotate(reason="threshold_reached")

    def mark_current_success(self):
        proxy = self.get_current_proxy()
        if proxy:
            proxy.mark_success()

    def mark_current_failure(self):
        proxy = self.get_current_proxy()
        if proxy:
            proxy.mark_failure()
        # Immediately rotate on failure
        self.rotate(reason="proxy_failure")

    def get_playwright_proxy(self) -> Optional[dict]:
        """Returns proxy config for Playwright. None in mock mode (no actual proxy)."""
        if self.mock_mode:
            return None  # Don't use real proxies in mock mode
        proxy = self.get_current_proxy()
        return proxy.playwright_proxy if proxy else None

    def status_report(self) -> dict:
        return {
            "total_proxies": len(self._proxies),
            "current_index": self._current_index,
            "view_count": self._view_count,
            "views_until_rotation": max(0, self._views_per_proxy - self._view_count),
            "proxies": [
                {
                    "city": p.city,
                    "type": p.proxy_type,
                    "success_rate": f"{p.success_rate:.1%}",
                }
                for p in self._proxies
            ],
        }
