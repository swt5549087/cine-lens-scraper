"""
B&H Photo Video cine lens scraper using Playwright.
Uses persistent browser context with system Chrome to bypass Cloudflare.
First run: headed mode to solve captcha (saves cookies to profile).
Subsequent runs: headless with saved cookies from persistent profile.
"""

import asyncio
import os
import random
import sys
from typing import Optional
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode

from playwright.async_api import async_playwright, Page, BrowserContext, TimeoutError as PlaywrightTimeout

from config_loader import config


USER_DATA_DIR = os.path.expanduser("~/.bh_scraper_profile")

# System Chrome executable
SYSTEM_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


class BHScraper:
    def __init__(self):
        self.config = config
        self.base_url = self.config["base_url"]
        self.sort = self.config["sort_param"]
        self.max_items = self.config["max_items"]
        self.items_per_page = self.config["items_per_page"]
        self.max_pages = (self.max_items + self.items_per_page - 1) // self.items_per_page

    def _build_url(self, page: int) -> str:
        parsed = urlparse(self.base_url)
        path = parsed.path.rstrip("/")
        if page > 1:
            path = f"{path}/pn/{page}"
        qs = parse_qs(parsed.query)
        qs["sort"] = [self.sort]
        return urlunparse((parsed.scheme, parsed.netloc, path, parsed.params, urlencode(qs, doseq=True), parsed.fragment))

    async def _random_delay(self):
        lo = self.config["scraping"]["page_delay_min"]
        hi = self.config["scraping"]["page_delay_max"]
        await asyncio.sleep(random.uniform(lo, hi))

    async def _scroll_page(self, page: Page):
        for _ in range(4):
            await page.evaluate("window.scrollBy(0, window.innerHeight * 0.7)")
            await asyncio.sleep(random.uniform(0.6, 1.5))
        await page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(0.5)

    async def _is_cloudflare(self, page: Page) -> bool:
        title = await page.title()
        return "Just a moment" in title

    async def _wait_for_products(self, page: Page, timeout: int = 20000) -> bool:
        selectors = ['[data-selenium="miniProductPage"]', 'a[href*="/c/product/"]']
        for sel in selectors:
            try:
                await page.wait_for_selector(sel, timeout=timeout)
                return True
            except PlaywrightTimeout:
                continue
        return False

    async def _scrape_page_with_retry(self, context: BrowserContext, page_num: int, max_retries: int = 3) -> Optional[str]:
        url = self._build_url(page_num)

        for attempt in range(max_retries):
            page = await context.new_page()
            try:
                await page.goto(url, timeout=60000, wait_until="domcontentloaded")
                try:
                    t = await page.title()
                    print(f"      Title: {t[:60]}")
                except:
                    pass

                if await self._is_cloudflare(page):
                    if attempt == 0:
                        print(f"      Cloudflare Turnstile detected, waiting...")
                    try:
                        # Wait up to 120s for captcha to resolve (user may manually solve)
                        await page.wait_for_selector(
                            '[data-selenium="miniProductPage"], a[href*="/c/product/"]',
                            timeout=120000
                        )
                        if await self._is_cloudflare(page):
                            print(f"      Still blocked after 120s")
                            return None
                    except PlaywrightTimeout:
                        print(f"      Timed out waiting for Cloudflare")
                        return None

                # Wait for product grid to render
                await page.wait_for_timeout(5000)
                if await self._is_cloudflare(page):
                    print(f"      Cloudflare still blocking after wait")
                    await page.close()
                    continue

                found = await self._wait_for_products(page)
                if found:
                    await self._scroll_page(page)
                    html = await page.content()
                    return html
                else:
                    print(f"      No products found on page")
                    return None
            except Exception as e:
                print(f"      Error: {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(3 * (attempt + 1))
            finally:
                await page.close()

        return None

    async def _scrape_all_async(self, headless: bool) -> Optional[list[str]]:
        pages_html = []
        use_system_chrome = os.path.exists(SYSTEM_CHROME)

        async with async_playwright() as p:
            os.makedirs(USER_DATA_DIR, exist_ok=True)

            print(f"  Mode: {'headless' if headless else 'headed'}, Chrome: {'system' if use_system_chrome else 'bundled'}")

            browser_kwargs = {
                "headless": headless,
                "args": [
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            }
            if use_system_chrome:
                browser_kwargs["executable_path"] = SYSTEM_CHROME
                browser_kwargs["channel"] = "chrome"

            # Try persistent context (saves cookies to profile dir)
            try:
                context = await p.chromium.launch_persistent_context(
                    user_data_dir=USER_DATA_DIR,
                    headless=headless,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                    ],
                    executable_path=SYSTEM_CHROME if use_system_chrome else None,
                    channel="chrome" if use_system_chrome else None,
                    user_agent=self.config["browser"]["user_agent"],
                    viewport={
                        "width": self.config["browser"]["viewport"]["width"],
                        "height": self.config["browser"]["viewport"]["height"],
                    },
                    locale="en-US",
                    timezone_id="America/New_York",
                )
            except Exception as e:
                print(f"  Persistent context failed ({e}), trying standard launch...")
                browser = await p.chromium.launch(**browser_kwargs)
                context = await browser.new_context(
                    user_agent=self.config["browser"]["user_agent"],
                    viewport={
                        "width": self.config["browser"]["viewport"]["width"],
                        "height": self.config["browser"]["viewport"]["height"],
                    },
                    locale="en-US",
                    timezone_id="America/New_York",
                )

            try:
                for page_num in range(1, self.max_pages + 1):
                    print(f"  Page {page_num}/{self.max_pages}:")
                    html = await self._scrape_page_with_retry(context, page_num)

                    if html:
                        pages_html.append(html)
                        print(f"      OK ({len(html)} chars)")
                    else:
                        print(f"      FAILED after retries")

                    if page_num < self.max_pages and html:
                        await self._random_delay()
            finally:
                await context.close()
                if 'browser' in locals():
                    await browser.close()

        return pages_html if pages_html else None

    def run(self) -> list[str]:
        # Try headless first (should work if profile has Cloudflare cookies)
        result = asyncio.run(self._scrape_all_async(headless=True))
        if result and len(result) >= 3:
            return result

        # Headless failed or got too few pages - try headed mode
        if not result or len(result) < 3:
            print("\n  Headless insufficient (need 3+ pages). Trying headed mode...")
        else:
            print("\n  Headless failed. Trying headed mode...")
        print("  A browser window will open. Solve any captcha, then it auto-closes.")

        result = asyncio.run(self._scrape_all_async(headless=False))
        if result and len(result) >= 3:
            return result

        if result:
            print(f"  WARNING: Only got {len(result)} pages. Data may be incomplete.")
            return result

        print("  ERROR: Both headless and headed mode failed.")
        raise RuntimeError("Failed to scrape B&H after all attempts")
