import logging
import time
from typing import Optional
import cloudscraper
import requests
from src.config import REQUEST_TIMEOUT

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "fa-IR,fa;q=0.95,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
}


class HttpClient:
    def __init__(self) -> None:
        # Keep cloudscraper's native browser-matched headers (overriding UA/Cache-Control
        # triggers Sucuri/Cloudproxy 502 on sites like iranhrs.org)
        self.scraper = cloudscraper.create_scraper(
            browser={"browser": "chrome", "platform": "windows", "desktop": True}
        )

    def get_text(self, url: str, retries: int = 3, referer: Optional[str] = None) -> str:
        headers = {}
        if referer:
            headers["Referer"] = referer
        last_err = None
        for attempt in range(1, retries + 1):
            try:
                resp = self.scraper.get(url, headers=headers or None, timeout=REQUEST_TIMEOUT)
                resp.raise_for_status()
                if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
                    resp.encoding = "utf-8"
                return resp.text
            except Exception as exc:
                last_err = exc
                logger.warning("Fetch failed (%d/%d) for %s: %s", attempt, retries, url, exc)
                if attempt < retries:
                    time.sleep(1.5 * attempt)
        raise RuntimeError(f"Failed to fetch {url}: {last_err}")

    def get_bytes(self, url: str, retries: int = 3, referer: Optional[str] = None) -> bytes:
        headers = {}
        if referer:
            headers["Referer"] = referer
        last_err = None
        for attempt in range(1, retries + 1):
            try:
                resp = self.scraper.get(url, headers=headers or None, timeout=REQUEST_TIMEOUT)
                resp.raise_for_status()
                return resp.content
            except Exception as exc:
                last_err = exc
                logger.warning("Image fetch failed (%d/%d) for %s: %s", attempt, retries, url, exc)
                if attempt < retries:
                    time.sleep(1.2 * attempt)
        raise RuntimeError(f"Failed to download image {url}: {last_err}")


http_client = HttpClient()
