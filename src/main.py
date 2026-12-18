import argparse
import json
import logging
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from typing import List

from src.config import (
    DRY_RUN,
    IMAGE_HOST_MODE,
    LOCAL_POSTS_PATH,
    PENDING_QUEUE_PATH,
    PUBLISH_DELAY_SECONDS,
    SOURCES,
)
from src.formatter import format_post_html
from src.image_processor import process_article_image
from src.models import ScrapedArticle
from src.scrapers import SCRAPER_REGISTRY
from src.scrapers.sanitizer import normalize_persian_key
from src.seo import build_blogger_labels, generate_search_description, generate_seo_permalink
from src.state import get_seen_sets, load_published_state, record_published_item, save_published_state

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("news_bot")


def collect_and_prepare(
    image_mode: str,
    use_dedup: bool = True,
    include_live_blogger_dedup: bool = True,
) -> List[ScrapedArticle]:
    if use_dedup:
        seen_urls, seen_titles, _ = get_seen_sets(include_live_blogger=include_live_blogger_dedup)
    else:
        seen_urls, seen_titles = set(), set()

    collected: List[ScrapedArticle] = []

    for source in SOURCES:
        scraper_fn = SCRAPER_REGISTRY.get(source.source_type)
        if not scraper_fn:
            logger.error("Unknown scraper type '%s' for source '%s'", source.source_type, source.key)
            continue

        logger.info(
            "Scraping [%s] (%s) — up to %d newest articles...",
            source.section_label,
            source.source_name,
            source.count,
        )
        try:
            articles = scraper_fn(source, seen_urls, seen_titles)
        except Exception as exc:
            logger.error("Source [%s] failed completely: %s", source.key, exc)
            continue

        logger.info("Found %d new article(s) in [%s].", len(articles), source.section_label)

        for art in articles:
            # Prevent cross-category duplicates within the same run
            tkey = normalize_persian_key(art.title)
            if art.url in seen_urls or tkey in seen_titles:
                logger.info("Skipping cross-category duplicate: %s", art.title[:60])
                continue
            seen_urls.add(art.url)
            seen_titles.add(tkey)

            # 1. Image download & optimization
            process_article_image(art, host_mode=image_mode)

            # 2. SEO metadata, labels, and custom English permalink slug
            art.blogger_labels = build_blogger_labels(art)
            art.search_description = generate_search_description(art)
            art.seo_permalink = generate_seo_permalink(art, slug_prefix=source.slug_prefix)

            # 3. Clean formatted RTL Blogger HTML
            art.formatted_html = format_post_html(art)

            if not art.published_at:
                art.published_at = datetime.now(timezone.utc).isoformat()

            collected.append(art)

    return collected


def save_articles_json(articles: List[ScrapedArticle], path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(articles),
        "articles": [asdict(a) for a in articles],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Saved %d prepared article(s) to %s", len(articles), path)


def publish_articles(articles_dicts: List[dict], dry_run: bool = False) -> int:
    if not articles_dicts:
        logger.info("No new articles to publish.")
        return 0

    if dry_run:
        for idx, art in enumerate(articles_dicts, start=1):
            logger.info(
                "[DRY RUN %d/%d] [%s] %s | slug=%s | labels=%s",
                idx,
                len(articles_dicts),
                art["section_label"],
                art["title"][:60],
                art["seo_permalink"],
                art["blogger_labels"],
            )
        return len(articles_dicts)

    from src.blogger_publisher import BloggerPublisher

    publisher = BloggerPublisher()
    state = load_published_state()
    published_count = 0

    # Publish oldest-first within batch so the newest article sits at the very top of the blog
    for idx, art in enumerate(reversed(articles_dicts), start=1):
        try:
            post_id, post_url = publisher.publish_post(
                title=art["title"],
                html_content=art["formatted_html"],
                labels=art["blogger_labels"],
                seo_permalink=art.get("seo_permalink", ""),
            )
            record_published_item(
                state=state,
                source_url=art["url"],
                title=art["title"],
                section_label=art["section_label"],
                blogger_post_id=post_id,
                blogger_url=post_url,
            )
            save_published_state(state)
            published_count += 1
            if idx < len(articles_dicts) and PUBLISH_DELAY_SECONDS > 0:
                time.sleep(PUBLISH_DELAY_SECONDS)
        except Exception as exc:
            logger.error("Failed publishing '%s': %s", art["title"][:60], exc)

    logger.info("Successfully published %d/%d article(s).", published_count, len(articles_dicts))
    return published_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Payane Tabeez Automated Blogger News Bot")
    parser.add_argument(
        "--mode",
        choices=["local", "prepare", "publish", "run"],
        default="local",
        help=(
            "local: scrape all 7 sources into data/local_posts.json for local preview server; "
            "prepare: scrape new posts & save media/ + pending queue (CI stage 1); "
            "publish: publish pending queue to Blogger API (CI stage 2); "
            "run: single-step scrape + publish."
        ),
    )
    parser.add_argument("--dry-run", action="store_true", help="Simulate publishing without calling Blogger API")
    args = parser.parse_args()
    dry_run = args.dry_run or DRY_RUN

    if args.mode == "local":
        articles = collect_and_prepare(
            image_mode="local",
            use_dedup=False,
            include_live_blogger_dedup=False,
        )
        save_articles_json(articles, LOCAL_POSTS_PATH)
        logger.info("Local preview dataset ready! Run 'python local_server.py' to inspect in browser.")
        return

    if args.mode == "prepare":
        articles = collect_and_prepare(
            image_mode=IMAGE_HOST_MODE or "github",
            use_dedup=True,
            include_live_blogger_dedup=True,
        )
        save_articles_json(articles, PENDING_QUEUE_PATH)
        return

    if args.mode == "publish":
        if not PENDING_QUEUE_PATH.exists():
            logger.info("No pending queue file found at %s.", PENDING_QUEUE_PATH)
            return
        data = json.loads(PENDING_QUEUE_PATH.read_text(encoding="utf-8"))
        articles_dicts = data.get("articles", [])
        publish_articles(articles_dicts, dry_run=dry_run)
        if not dry_run:
            PENDING_QUEUE_PATH.unlink(missing_ok=True)
        return

    if args.mode == "run":
        articles = collect_and_prepare(
            image_mode=IMAGE_HOST_MODE,
            use_dedup=True,
            include_live_blogger_dedup=True,
        )
        publish_articles([asdict(a) for a in articles], dry_run=dry_run)


if __name__ == "__main__":
    main()
