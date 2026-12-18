import logging
import re
from typing import List, Set
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from src.models import ScrapedArticle, SourceConfig
from src.scrapers.http_client import http_client
from src.scrapers.sanitizer import (
    clean_tags,
    clean_title,
    clean_whitespace,
    extract_json_ld_objects,
    find_meta,
    normalize_persian_key,
    sanitize_body_container,
)

logger = logging.getLogger(__name__)

RF_BASE = "https://www.radiofarda.com"
RF_IGNORE_TAGS = {
    "بایگانی",
    "گزارش‌های خبری",
    "تیتر اول",
    "تیتر دوم",
    "تیتر سوم",
    "برگزیده",
    "رادیو فردا",
    "خبرهای کوتاه",
    "اخبار کوتاه",
    "تازه‌ترین‌ها",
    "تازه",
}


def _extract_listing_urls(source: SourceConfig, limit: int) -> List[str]:
    html = http_client.get_text(source.category_url)
    soup = BeautifulSoup(html, "lxml")

    urls: List[str] = []
    seen: Set[str] = set()

    # Main archive list on RadioFarda Iran-politics
    items = soup.select("ul.archive-list li.archive-list__item .media-block a[href^='/a/']")
    if not items:
        items = soup.select("#content .media-block a[href^='/a/']")

    for link in items:
        href = (link.get("href") or "").strip()
        if not href.startswith("/a/"):
            continue
        full_url = urljoin(RF_BASE, href)
        if full_url not in seen:
            seen.add(full_url)
            urls.append(full_url)
            if len(urls) >= limit:
                break

    return urls


def _extract_slug(url: str) -> str:
    # /a/<english-slug>/<numeric-id>.html
    parts = [p for p in urlparse(url).path.split("/") if p]
    if len(parts) >= 2 and parts[0] == "a":
        seg = parts[1]
        if re.fullmatch(r"[a-zA-Z0-9\-_]+", seg):
            return seg.lower()
    return ""


def _upgrade_rferl_image(url: str) -> str:
    if not url:
        return ""
    # Upgrade thumbnail width like _w250_r1_s.jpg to crisp _w1200_r1_s.jpg
    return re.sub(r"_w\d+_", "_w1200_", url)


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
    title = clean_title(raw_title, suffixes=["- رادیو فردا", "| رادیو فردا"])
    if not title:
        return None

    # High-res cover image + caption
    lead_image = find_meta(soup, "og:image")
    caption = ""
    cover = soup.select_one(".cover-media")
    if cover:
        cap_el = cover.select_one(".caption, figcaption")
        if cap_el:
            caption = clean_whitespace(cap_el.get_text(" ", strip=True))
        if not lead_image:
            img = cover.find("img")
            if img:
                lead_image = _upgrade_rferl_image((img.get("data-src") or img.get("src") or "").strip())

    published_at = find_meta(soup, "article:published_time")
    if not published_at and news_ld:
        published_at = str(news_ld.get("datePublished") or "")

    # Extract clean tags from JSON-LD keywords
    raw_tags: List[str] = []
    if news_ld and news_ld.get("keywords"):
        kw = news_ld["keywords"]
        if isinstance(kw, list):
            raw_tags = [str(x) for x in kw]
        elif isinstance(kw, str):
            raw_tags = [x.strip() for x in re.split(r"[,،]", kw)]
    tags = clean_tags(raw_tags, source.section_label, ignore_list=RF_IGNORE_TAGS, max_tags=5)

    body_container = soup.select_one("#article-content .wsw") or soup.select_one(".wsw")
    if not body_container:
        logger.warning("RadioFarda .wsw body not found for %s", url)
        return None

    body_html, plain_text = sanitize_body_container(
        body_container,
        extra_remove_selectors=[
            ".wsw__embed",
            ".media-pholder",
            ".c-mmp",
            ".pangea-embed",
            ".infobox",
        ],
    )
    if len(plain_text) < 120:
        logger.warning("RadioFarda article too short, skipping: %s", url)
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
        lead_image_caption=caption or title,
        tags=tags,
        source_slug=_extract_slug(url),
    )


def scrape_radiofarda(source: SourceConfig, seen_urls: Set[str], seen_titles: Set[str]) -> List[ScrapedArticle]:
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
