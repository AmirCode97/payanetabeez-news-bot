import logging
import re
from typing import List, Set
from urllib.parse import urlparse
import feedparser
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

IRANHRS_IGNORE_TAGS = {
    "آرشیو قضات مرگ قضات صادر کننده احکام اعدام در ایران",
    "قضات مرگ",
    "کانون حقوق بشر ایران",
}


def _extract_listing_urls(source: SourceConfig, limit: int) -> List[str]:
    urls: List[str] = []
    seen: Set[str] = set()
    try:
        html = http_client.get_text(source.category_url)
        soup = BeautifulSoup(html, "lxml")
        main_col = soup.select_one(".jeg_main_content, .jeg_archive_content, .jeg_posts_wrap") or soup
        for art in main_col.select("article.jeg_post"):
            link = art.select_one("h3.jeg_post_title a, h2.jeg_post_title a")
            if not link or not link.get("href"):
                continue
            href = link["href"].strip()
            if href not in seen and "iranhrs.org/" in href:
                seen.add(href)
                urls.append(href)
                if len(urls) >= limit:
                    break
    except Exception as exc:
        logger.warning("IranHRS HTML listing failed for %s: %s", source.key, exc)

    if not urls and source.rss_url:
        try:
            rss_text = http_client.get_text(source.rss_url)
            feed = feedparser.parse(rss_text)
            for entry in feed.entries[:limit]:
                href = (entry.get("link") or "").strip()
                if href and href not in seen:
                    seen.add(href)
                    urls.append(href)
        except Exception as exc:
            logger.error("IranHRS RSS fallback also failed for %s: %s", source.key, exc)

    return urls


def _extract_slug(url: str) -> str:
    path = urlparse(url).path.strip("/")
    seg = path.split("/")[-1] if path else ""
    if re.fullmatch(r"[a-zA-Z0-9\-_]+", seg):
        return seg.lower()
    return ""


def _parse_article(url: str, source: SourceConfig) -> ScrapedArticle | None:
    html = http_client.get_text(url, referer=source.category_url)
    soup = BeautifulSoup(html, "lxml")

    h1 = soup.select_one("h1.jeg_post_title") or soup.find("h1")
    raw_title = h1.get_text(" ", strip=True) if h1 else find_meta(soup, "og:title")
    title = clean_title(raw_title, suffixes=["- کانون حقوق بشر ایران", "| کانون حقوق بشر ایران"])
    if not title:
        return None

    # High-res image: og:image is the full uncropped WordPress upload
    lead_image = find_meta(soup, "og:image")
    if not lead_image:
        feat = soup.select_one(".jeg_featured img, .featured_image img")
        if feat:
            lead_image = (feat.get("data-src") or feat.get("src") or "").strip()
            # Strip WordPress crop suffix like -750x375
            lead_image = re.sub(r"-\d+x\d+(?=\.(?:jpg|jpeg|png|webp)$)", "", lead_image, flags=re.I)

    # Published time
    published_at = find_meta(soup, "article:published_time")
    if not published_at:
        for obj in extract_json_ld_objects(soup):
            if obj.get("datePublished"):
                published_at = str(obj["datePublished"])
                break

    # Article body strictly inside .content-inner
    body_container = soup.select_one(".content-inner") or soup.select_one(".entry-content")
    if not body_container:
        return None

    # Extract article-specific tags BEFORE decomposing .jeg_post_tags
    raw_tags = [a.get_text(" ", strip=True) for a in soup.select(".jeg_post_tags a")]
    tags = clean_tags(raw_tags, source.section_label, ignore_list=IRANHRS_IGNORE_TAGS, max_tags=5)

    body_html, plain_text = sanitize_body_container(
        body_container,
        extra_remove_selectors=[
            ".jeg_post_tags",
            ".jeg_share_bottom_container",
            ".jeg_share_top_container",
            ".wp-block-image",
            ".jeg_ad",
        ],
    )
    if len(plain_text) < 120:
        logger.warning("IranHRS article too short, skipping: %s", url)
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
        source_slug=_extract_slug(url),
    )


def scrape_iranhrs(source: SourceConfig, seen_urls: Set[str], seen_titles: Set[str]) -> List[ScrapedArticle]:
    # Only inspect top `count` newest items so we don't dig backward into archives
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
