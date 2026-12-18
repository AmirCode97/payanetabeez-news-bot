import logging
import re
from typing import List, Set
import feedparser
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

HRA_IGNORE_TAGS = {
    "خبرگزاری هرانا",
    "هرانا",
    "مجموعه فعالین حقوق بشر در ایران",
}


def _extract_listing_urls(source: SourceConfig, limit: int) -> List[str]:
    urls: List[str] = []
    seen: Set[str] = set()
    try:
        html = http_client.get_text(source.category_url)
        soup = BeautifulSoup(html, "lxml")
        # Strictly select articles inside the main category list (excludes /bank/ sidebar)
        for link in soup.select("div.postss div.post-item h2 a, div.postss div.post-item a"):
            href = (link.get("href") or "").strip()
            if not href or "/bank/" in href or "/category/" in href:
                continue
            if "hra-news.org/" in href and href not in seen:
                seen.add(href)
                urls.append(href)
                if len(urls) >= limit:
                    break
    except Exception as exc:
        logger.warning("HRA HTML listing failed for %s: %s", source.key, exc)

    if not urls and source.rss_url:
        try:
            rss_text = http_client.get_text(source.rss_url)
            feed = feedparser.parse(rss_text)
            for entry in feed.entries[:limit]:
                href = (entry.get("link") or "").strip()
                if href and "/bank/" not in href and href not in seen:
                    seen.add(href)
                    urls.append(href)
        except Exception as exc:
            logger.error("HRA RSS fallback failed for %s: %s", source.key, exc)

    return urls


def _parse_article(url: str, source: SourceConfig) -> ScrapedArticle | None:
    html = http_client.get_text(url, referer=source.category_url)
    soup = BeautifulSoup(html, "lxml")

    title_el = soup.select_one("h2.single-post-title") or soup.select_one("h1.single-post-title") or soup.find("h1")
    raw_title = title_el.get_text(" ", strip=True) if title_el else find_meta(soup, "og:title")
    title = clean_title(raw_title, suffixes=["- خبرگزاری هرانا", "| خبرگزاری هرانا"])
    if not title:
        return None

    # High-res lead image: og:image is always the article's true full image (never sidebar prisoner photo)
    lead_image = find_meta(soup, "og:image")
    if not lead_image:
        for obj in extract_json_ld_objects(soup):
            if obj.get("@type") == "ImageObject" and obj.get("url"):
                lead_image = str(obj["url"])
                break
    # Avoid generic placeholder logo if somehow returned
    if lead_image and "banner01" in lead_image:
        lead_image = ""

    published_at = find_meta(soup, "article:published_time")
    if not published_at:
        for obj in extract_json_ld_objects(soup):
            if obj.get("datePublished"):
                published_at = str(obj["datePublished"])
                break

    body_container = soup.select_one(".single-post-content")
    if not body_container:
        return None

    raw_tags = [a.get_text(" ", strip=True) for a in soup.select("a[rel='tag']")]
    tags = clean_tags(raw_tags, source.section_label, ignore_list=HRA_IGNORE_TAGS, max_tags=5)

    body_html, plain_text = sanitize_body_container(
        body_container,
        extra_remove_selectors=[
            ".addtoany_share_save_container",
            ".single-post-tags",
            ".related-posts",
        ],
    )
    if len(plain_text) < 100:
        logger.warning("HRA article too short, skipping: %s", url)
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


def scrape_hra(source: SourceConfig, seen_urls: Set[str], seen_titles: Set[str]) -> List[ScrapedArticle]:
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
