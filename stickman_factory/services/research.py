"""Headless-browser research with Crawl4AI. On by default; BROWSER=off disables it."""
import asyncio
import os
from urllib.parse import quote_plus

WIKI = "https://en.wikipedia.org/wiki/"
TOPICS = {
    "discipline_vs_doubt": "Self-control",
    "boundaries": "Personal_boundaries",
    "obsession": "Grit_(personality_trait)",
    "quiet_sacrifice": "Altruism",
    "betrayal_to_loyalty": "Loyalty",
    "resilience": "Psychological_resilience",
}


def research_url(emotion: str, theme_hint: str) -> str:
    custom = os.getenv("RESEARCH_URL", "").strip()
    if custom:
        return custom
    if theme_hint.strip():
        return f"{WIKI}Special:Search?go=Go&search={quote_plus(theme_hint.strip())}"
    return WIKI + TOPICS.get(emotion, "Motivation")


def fetch_research(emotion: str = "", theme_hint: str = "", limit: int = 2000) -> str:
    if os.getenv("BROWSER", "").strip().lower() == "off":
        return ""
    url = research_url(emotion, theme_hint)
    try:
        from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

        async def _crawl() -> str:
            selector = "#mw-content-text p" if url.startswith(WIKI) else None
            config = CrawlerRunConfig(css_selector=selector, page_timeout=45000, verbose=False)
            async with AsyncWebCrawler() as crawler:
                result = await crawler.arun(url=url, config=config)
                return str(result.markdown or "") if result.success else ""

        text = asyncio.run(_crawl())[:limit]
        print(f"Browser read {len(text)} characters from {url}")
        return text
    except Exception as exc:
        print(f"Research skipped: {exc}")
        return ""
