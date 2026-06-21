"""
Quick script to run the LinkedIn scraper in LIVE mode.

Usage:
    python run_scraper.py --keywords "Data Scientist" "Risk Manager" --count 5
    python run_scraper.py --keywords "AML Analyst" --count 3 --proxy "http://user:pass@host:port"
"""

import asyncio
import argparse
import json
import os
import sys
from urllib.parse import urlparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _parse_proxy_url(url: str) -> dict:
    """
    Parse any standard proxy URL into the dict format ProxyManager expects.

    Supports:
      http://user:pass@host:port          (Bright Data, Oxylabs, Smartproxy, IPRoyal, Webshare…)
      socks5://user:pass@host:port        (some providers)
      http://host:port                    (no auth)
    """
    parsed = urlparse(url)
    proxy_type = "residential"
    return {
        "host": parsed.hostname,
        "port": parsed.port,
        "username": parsed.username or None,
        "password": parsed.password or None,
        "type": proxy_type,
    }

from loguru import logger
from scraper.pipeline.orchestrator import LinkedInScraper


async def main():
    parser = argparse.ArgumentParser(description="LinkedIn Scraper")
    parser.add_argument("--keywords", nargs="+", required=True, help="Search keywords")
    parser.add_argument("--count", type=int, default=5, help="Max profiles per keyword")
    parser.add_argument("--email", default=os.getenv("LINKEDIN_EMAIL"), help="LinkedIn email")
    parser.add_argument("--password", default=os.getenv("LINKEDIN_PASSWORD"), help="LinkedIn password")
    parser.add_argument("--proxy", default=None, help="Proxy URL e.g. http://user:pass@host:port")
    parser.add_argument("--mock", action="store_true", help="Use mock mode (no real LinkedIn)")
    parser.add_argument("--output", default="scraped_profiles.json", help="Output JSON file")
    args = parser.parse_args()

    # Validate credentials for live mode
    if not args.mock:
        if not args.email or not args.password:
            print("\n[ERROR] LinkedIn credentials required for live mode.")
            print("Either set env vars or pass --email / --password:\n")
            print("  export LINKEDIN_EMAIL=your@email.com")
            print("  export LINKEDIN_PASSWORD=yourpassword")
            print("\nOr use mock mode:  python run_scraper.py --mock --keywords 'Data Scientist'\n")
            sys.exit(1)

    # Build proxy list — parse URL into components ProxyManager expects
    proxy_list = None
    if args.proxy:
        proxy_list = [_parse_proxy_url(args.proxy)]

    logger.info(f"Mode: {'MOCK' if args.mock else 'LIVE'}")
    logger.info(f"Keywords: {args.keywords}")
    logger.info(f"Max profiles per keyword: {args.count}")
    if not args.mock:
        logger.info(f"Account: {args.email}")
        logger.info(f"Proxy: {args.proxy or 'none (direct connection)'}")

    scraper = LinkedInScraper(
        keywords=args.keywords,
        max_profiles=args.count,
        mock_mode=args.mock,
        email=args.email,
        password=args.password,
        proxy_list=proxy_list,
    )

    results = await scraper.run()

    # Collect all profiles
    all_profiles = []
    for search_result in results:
        for p in search_result.profiles:
            all_profiles.append(p.dict())

    # Save to JSON
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(all_profiles, f, ensure_ascii=False, indent=2, default=str)

    print(f"\n✓ Scraped {len(all_profiles)} profiles → {args.output}")
    for r in results:
        print(f"  [{r.keyword}]: {len(r.profiles)} profiles")


if __name__ == "__main__":
    asyncio.run(main())
