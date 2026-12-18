import logging
import re
from typing import List, Set
from urllib.parse import urljoin
from bs4 import BeautifulSoup

from src.models import ScrapedArticle, SourceConfig
from src.scrapers.http_client import http_client
from src.scrapers.sanitizer import (
    clean_tags,
    clean_title,
    extract_json_ld_objects,
    find_meta,
    normalize_persian_key,
    sanitize_body_container,
)

logger = logging.getLogger(__name__)

HENGAW_BASE = "https://hengaw.org"
HENGAW_IGNORE_TAGS = {
    "اخبار",
    "هه‌نگاو",
    "هه نگاو",
    "Hengaw",
}


def _extract_listing_urls(source: SourceConfig, limit: int) -> List[str]:
    html = http_client.get_text(source.category_url)
    soup = BeautifulSoup(html, "lxml")

    detention_urls: List[str] = []
    fallback_urls: List[str] = []
    seen: Set[str] = set()

    for link in soup.select("a.mantine-Card-root[href^='/fa/content/'], a[href^='/fa/content/']"):
        href = (link.get("href") or "").strip()
        if not href:
            continue
        full_url = urljoin(HENGAW_BASE, href)
        if full_url in seen:
            continue
        seen.add(full_url)
        if "detention" in href.lower():
            detention_urls.append(full_url)
        else:
            fallback_urls.append(full_url)

    ordered = detention_urls + fallback_urls
    return ordered[:limit]


def _find_body_container(soup: BeautifulSoup):
    # Match Mantine/Next CSS-module body class (e.g. DJAVYG_body)
    body = soup.select_one("div[class*='_body']")
    if body and len(body.find_all("p")) >= 1:
        return body

    # Fallback: walk from h1 to sibling/cousin container with multiple paragraphs
    h1 = soup.find("h1")
    if h1:
        cur = h1.parent
        for _ in range(5):
            if not cur:
                break
            for div in cur.find_all("div"):
                ps = div.find_all("p", recursive=False)
                if len(ps) >= 2 and sum(len(p.get_text(strip=True)) for p in ps) > 150:
                    return div
            cur = cur.parent
    return None


def _parse_article(url: str, source: SourceConfig) -> ScrapedArticle | None:
    html = http_client.get_text(url, referer=source.category_url)
    soup = BeautifulSoup(html, "lxml")

    news_ld = None
    for obj in extract_json_ld_objects(soup):
        if obj.get("@type") in ("NewsArticle", "Article"):
            news_ld = obj
            break

    h1 = soup.find("h1")
    raw_title = (
        (h1.get_text(" ", strip=True) if h1 else "")
        or (news_ld.get("headline") if news_ld else "")
        or find_meta(soup, "og:title")
    )
    title = clean_title(raw_title, suffixes=["| هه‌نگاو", "| Hengaw", "- هه‌نگاو"])
    if not title:
        return None

    # Prefer full 1920x1080 hero image inside article, fallback to og:image (1200x630)
    lead_image = ""
    if h1 and h1.parent:
        article_stack = h1.parent
        for _ in range(4):
            if article_stack.parent:
                article_stack = article_stack.parent
        for img in article_stack.find_all("img"):
            src = (img.get("src") or "").strip()
            if "/api/media/file/" in src and "favicon" not in src.lower():
                lead_image = urljoin(HENGAW_BASE, src)
                break
    if not lead_image:
        lead_image = find_meta(soup, "og:image")
    if not lead_image and news_ld and news_ld.get("image"):
        img_val = news_ld["image"]
        lead_image = img_val[0] if isinstance(img_val, list) else str(img_val)
    if lead_image and lead_image.startswith("/"):
        lead_image = urljoin(HENGAW_BASE, lead_image)

    published_at = find_meta(soup, "article:published_time")
    if not published_at and news_ld:
        published_at = str(news_ld.get("datePublished") or "")

    # Extract tags from NewsArticle JSON-LD keywords
    raw_tags: List[str] = []
    if news_ld and news_ld.get("keywords"):
        kw = news_ld["keywords"]
        if isinstance(kw, list):
            raw_tags = [str(x) for x in kw]
        elif isinstance(kw, str):
            raw_tags = [x.strip() for x in re.split(r"[,،]", kw)]
    tags = clean_tags(raw_tags, source.section_label, ignore_list=HENGAW_IGNORE_TAGS, max_tags=5)

    body_container = _find_body_container(soup)
    if not body_container:
        logger.warning("Hengaw body container not found for %s", url)
        return None

    body_html, plain_text = sanitize_body_container(body_container)
    if len(plain_text) < 100:
        logger.warning("Hengaw article too short, skipping: %s", url)
        return None

    return ScrapedArticle(
        source_key=source.key,
        section_label=source.section_label,
        source_name=source.source_name,
        source_home=source.source_home,
        url=url,
        title=title,
        body_html=body_html,
        plain_text=plain_text,
        published_at=published_at,
        lead_image_url=lead_image,
        lead_image_caption=title,
        tags=tags,
        source_slug="",
    )


def scrape_hengaw(source: SourceConfig, seen_urls: Set[str], seen_titles: Set[str]) -> List[ScrapedArticle]:
    urls = _extract_listing_urls(source, limit=source.count)
    articles: List[ScrapedArticle] = []

    for url in urls:
        if url in seen_urls:
            logger.info("[%s] Already published (URL), skipping: %s", source.key, url)
            continue
        try:
            art = _parse_article(url, source)
            if not art:
                continue
            if normalize_persian_key(art.title) in seen_titles:
                logger.info("[%s] Already published (title), skipping: %s", source.key, art.title)
                continue
            articles.append(art)
        except Exception as exc:
            logger.error("[%s] Error parsing %s: %s", source.key, url, exc)

    return articles
