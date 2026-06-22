"""
Human behavior simulation layer.

Simulates realistic human interaction patterns to pass LinkedIn's
ML-based behavioral analysis:
- Gaussian-distributed delays between actions
- Bezier-curve mouse movements
- Realistic scroll patterns (velocity + pauses)
- Typing with per-keystroke delays
- Session structure: view N profiles → long break → resume
"""

from __future__ import annotations
import asyncio
import random
import math
import time
from typing import Sequence
from playwright.async_api import Page
from loguru import logger


def gaussian_delay(mean: float, std: float, min_val: float = 0.5) -> float:
    """Generate human-like delay using Gaussian distribution."""
    delay = random.gauss(mean, std)
    return max(min_val, delay)


async def think_pause(page: Page, min_s: float = 0.8, max_s: float = 2.5):
    """Simulate the pause a human makes before interacting."""
    await asyncio.sleep(gaussian_delay((min_s + max_s) / 2, 0.4, min_s))


async def reading_pause(page: Page, content_length: int = 500):
    """Longer pause to simulate reading the page content."""
    words = content_length / 5
    wpm = random.gauss(220, 40)  # Average reading speed
    read_time = (words / wpm) * 60
    read_time = max(2.0, min(read_time, 12.0))
    await asyncio.sleep(read_time + random.gauss(0, 0.5))


def bezier_points(
    start: tuple[float, float],
    end: tuple[float, float],
    steps: int = 20,
) -> list[tuple[float, float]]:
    """
    Generate Bezier curve waypoints between two screen coordinates.
    Uses a random control point to create natural-looking curves.
    """
    x0, y0 = start
    x1, y1 = end

    # Random control point slightly off the direct path
    mid_x = (x0 + x1) / 2 + random.gauss(0, abs(x1 - x0) * 0.15)
    mid_y = (y0 + y1) / 2 + random.gauss(0, abs(y1 - y0) * 0.15)

    points = []
    for i in range(steps + 1):
        t = i / steps
        # Quadratic Bezier formula
        x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * mid_x + t ** 2 * x1
        y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * mid_y + t ** 2 * y1
        # Add tiny human tremor
        x += random.gauss(0, 0.5)
        y += random.gauss(0, 0.5)
        points.append((x, y))
    return points


async def move_mouse_human(
    page: Page,
    target_x: float,
    target_y: float,
    duration_ms: int = 600,
):
    """Move mouse along a Bezier curve to simulate human hand movement."""
    current_pos = await page.evaluate("() => ({ x: window.mouseX || 500, y: window.mouseY || 400 })")
    start = (current_pos.get("x", 500), current_pos.get("y", 400))
    end = (target_x, target_y)

    points = bezier_points(start, end, steps=random.randint(15, 25))
    step_delay = duration_ms / len(points) / 1000.0

    for x, y in points:
        await page.mouse.move(x, y)
        await asyncio.sleep(step_delay + random.gauss(0, step_delay * 0.1))


async def click_element_human(page: Page, selector: str):
    """Locate element, move mouse there naturally, then click."""
    element = await page.query_selector(selector)
    if element is None:
        logger.warning(f"Element not found for human click: {selector}")
        return

    box = await element.bounding_box()
    if box is None:
        return

    # Click slightly off-center (humans don't click exact center)
    target_x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
    target_y = box["y"] + box["height"] * random.uniform(0.3, 0.7)

    await move_mouse_human(page, target_x, target_y)
    await asyncio.sleep(gaussian_delay(0.15, 0.05, 0.05))  # hover pause
    await page.mouse.click(target_x, target_y)


async def scroll_page_human(
    page: Page,
    direction: str = "down",
    distance: int = 800,
):
    """
    Scroll with realistic velocity: gradual acceleration then deceleration.
    Occasionally scrolls back up slightly (humans re-read things).
    """
    # Wheel events fire at current mouse position. Move to center of viewport
    # so they land on the main scrollable content, not the fixed navbar.
    vp = page.viewport_size or {"width": 1280, "height": 800}
    await page.mouse.move(vp["width"] // 2, vp["height"] // 2)

    scroll_steps = random.randint(8, 15)
    step_distance = distance / scroll_steps
    sign = 1 if direction == "down" else -1

    for i in range(scroll_steps):
        # Ease in-out velocity profile
        t = i / scroll_steps
        velocity = math.sin(math.pi * t)  # peaks at midpoint
        current_step = int(step_distance * (0.5 + velocity * 0.5))

        await page.mouse.wheel(0, sign * current_step)
        await asyncio.sleep(gaussian_delay(0.08, 0.03, 0.02))

    # 20% chance of slight scroll-back (re-reading behavior)
    if random.random() < 0.2:
        await asyncio.sleep(gaussian_delay(0.5, 0.2))
        back_amount = random.randint(100, 300)
        await page.mouse.wheel(0, -back_amount)
        await asyncio.sleep(gaussian_delay(0.3, 0.1))


async def type_human(page: Page, selector: str, text: str, wpm: float = 55):
    """Type text with realistic per-character delays and occasional mistakes."""
    await click_element_human(page, selector)
    await asyncio.sleep(gaussian_delay(0.3, 0.1))

    char_delay_ms = (60_000 / (wpm * 5))  # ms per character at given WPM

    for char in text:
        await page.keyboard.type(char)
        # Variable delay per keystroke + word boundary pauses
        delay = gaussian_delay(char_delay_ms / 1000, char_delay_ms / 5000, 0.05)
        if char == " ":
            delay += gaussian_delay(0.05, 0.02)  # extra pause between words
        await asyncio.sleep(delay)


class SessionPlanner:
    """
    Plans realistic LinkedIn session structure.

    Humans don't scrape 1000 profiles non-stop. They:
    - View 15-40 profiles per session over 2-4 hours
    - Take breaks every 30-60 minutes
    - Are more active 9am-6pm in their local timezone
    - Don't connect with everyone they view
    """

    def __init__(self, max_profiles_per_session: int = 30):
        self.max_profiles_per_session = max_profiles_per_session
        self._profiles_this_session = 0
        self._session_start = time.time()
        self._break_interval = random.uniform(1800, 2700)  # 30-45 min
        self._last_break = time.time()

    def should_take_break(self) -> bool:
        elapsed = time.time() - self._last_break
        return elapsed >= self._break_interval or self._profiles_this_session >= self.max_profiles_per_session

    def should_end_session(self) -> bool:
        session_duration = time.time() - self._session_start
        return (
            self._profiles_this_session >= self.max_profiles_per_session
            or session_duration >= 4 * 3600  # 4 hour max
        )

    async def take_break(self, reason: str = "scheduled"):
        break_minutes = random.uniform(25, 75)
        logger.info(f"Taking {break_minutes:.0f} minute break ({reason})...")
        self._last_break = time.time()
        self._break_interval = random.uniform(1800, 2700)  # 30-45 min
        self._profiles_this_session = 0
        await asyncio.sleep(break_minutes * 60)

    def record_profile_view(self):
        self._profiles_this_session += 1

    async def inter_profile_delay(self):
        """Delay between viewing two profiles.

        Shorter than before because _simulate_profile_interactions already
        spends 10–30s doing real on-page actions, making the session look
        human without needing 3-min idle waits.
        """
        delay = random.uniform(30, 65) + random.gauss(0, 8)
        delay = max(30, delay)  # hard floor: 30s
        # 15% chance of longer distracted pause (1–3 min)
        if random.random() < 0.15:
            delay += random.uniform(70, 200)
        logger.debug(f"Inter-profile delay: {delay:.0f}s ({delay/60:.1f} min)")
        await asyncio.sleep(delay)

    async def inter_search_delay(self):
        """Delay between search actions."""
        delay = gaussian_delay(20, 7, 10)
        await asyncio.sleep(delay)

    def status(self) -> dict:
        return {
            "profiles_this_session": self._profiles_this_session,
            "session_age_minutes": (time.time() - self._session_start) / 60,
            "next_break_in_minutes": max(0, (self._break_interval - (time.time() - self._last_break)) / 60),
        }
