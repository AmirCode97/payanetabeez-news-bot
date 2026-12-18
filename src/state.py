import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Set, Tuple

from src.config import BLOGGER_BLOG_URL, PUBLISHED_STATE_PATH
from src.scrapers.http_client import http_client
from src.scrapers.sanitizer import normalize_persian_key

logger = logging.getLogger(__name__)
MAX_STORED_ITEMS = 3000


def load_published_state(path: Path = PUBLISHED_STATE_PATH) -> Dict:
    if not path.exists():
        return {"items": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data
    except Exception as exc:
        logger.warning("Could not read %s: %s", path, exc)
    return {"items": []}


def save_published_state(state: Dict, path: Path = PUBLISHED_STATE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    items = state.get("items", [])
    if len(items) > MAX_STORED_ITEMS:
        state["items"] = items[-MAX_STORED_ITEMS:]
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def record_published_item(
    state: Dict,
    source_url: str,
    title: str,
    section_label: str,
    blogger_post_id: str = "",
    blogger_url: str = "",
) -> None:
    state.setdefault("items", []).append(
        {
            "source_url": source_url,
            "title": title,
            "title_key": normalize_persian_key(title),
            "section": section_label,
            "blogger_post_id": blogger_post_id,
            "blogger_url": blogger_url,
            "published_at": datetime.now(timezone.utc).isoformat(),
        }
    )


def get_seen_sets(include_live_blogger: bool = True) -> Tuple[Set[str], Set[str], Dict]:
    state = load_published_state()
    seen_urls: Set[str] = set()
    seen_titles: Set[str] = set()

    for item in state.get("items", []):
        if item.get("source_url"):
            seen_urls.add(item["source_url"])
        if item.get("title_key"):
            seen_titles.add(item["title_key"])
        elif item.get("title"):
            seen_titles.add(normalize_persian_key(item["title"]))

    if include_live_blogger and BLOGGER_BLOG_URL:
        try:
            feed_url = f"{BLOGGER_BLOG_URL}/feeds/posts/default?alt=json&max-results=100"
            raw = http_client.get_text(feed_url, retries=2)
            feed = json.loads(raw)
            entries = feed.get("feed", {}).get("entry", [])
            for entry in entries:
                t = entry.get("title", {}).get("$t", "")
                if t:
                    seen_titles.add(normalize_persian_key(t))
            logger.info("Loaded %d existing titles from live Blogger feed for deduplication.", len(entries))
        except Exception as exc:
            logger.warning("Could not fetch live Blogger feed for dedup (continuing with local state): %s", exc)

    return seen_urls, seen_titles, state
