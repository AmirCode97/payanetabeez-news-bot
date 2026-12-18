import logging
import time
from typing import Any, Dict, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from src.config import (
    BLOGGER_BLOG_ID,
    BLOGGER_CLIENT_ID,
    BLOGGER_CLIENT_SECRET,
    BLOGGER_REFRESH_TOKEN,
)

logger = logging.getLogger(__name__)

BLOGGER_SCOPES = ["https://www.googleapis.com/auth/blogger"]
TOKEN_URI = "https://oauth2.googleapis.com/token"


class BloggerPublisher:
    def __init__(
        self,
        blog_id: str = BLOGGER_BLOG_ID,
        client_id: str = BLOGGER_CLIENT_ID,
        client_secret: str = BLOGGER_CLIENT_SECRET,
        refresh_token: str = BLOGGER_REFRESH_TOKEN,
    ) -> None:
        if not all([blog_id, client_id, client_secret, refresh_token]):
            raise ValueError(
                "Missing Blogger API credentials. Set BLOGGER_BLOG_ID, "
                "BLOGGER_CLIENT_ID, BLOGGER_CLIENT_SECRET, and BLOGGER_REFRESH_TOKEN."
            )
        self.blog_id = blog_id
        self.creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri=TOKEN_URI,
            client_id=client_id,
            client_secret=client_secret,
            scopes=BLOGGER_SCOPES,
        )
        self.creds.refresh(Request())
        self.service = build("blogger", "v3", credentials=self.creds, cache_discovery=False)

    def _ensure_fresh_token(self) -> None:
        if not self.creds.valid or self.creds.expired:
            self.creds.refresh(Request())

    def publish_post(
        self,
        title: str,
        html_content: str,
        labels: list[str],
        seo_permalink: str = "",
    ) -> Tuple[str, str]:
        """
        Publish a post to Blogger using the 2-step SEO Custom Permalink Trick:
          1. Insert live post with the short English SEO slug as temporary title
             -> Blogger locks the permanent URL as /YYYY/MM/<seo-slug>.html
          2. Immediately patch the post title to the exact Persian title
             -> Display title becomes Persian while the clean SEO URL stays locked!
        Returns: (post_id, post_url)
        """
        self._ensure_fresh_token()

        use_slug_trick = bool(seo_permalink and len(seo_permalink) >= 3)
        initial_title = seo_permalink if use_slug_trick else title

        payload: Dict[str, Any] = {
            "kind": "blogger#post",
            "blog": {"id": self.blog_id},
            "title": initial_title,
            "content": html_content,
            "labels": labels,
        }

        created = None
        for attempt in range(1, 4):
            try:
                created = (
                    self.service.posts()
                    .insert(blogId=self.blog_id, body=payload, isDraft=False)
                    .execute()
                )
                break
            except HttpError as err:
                status = err.resp.status if err.resp else 0
                logger.warning("Blogger insert failed (attempt %d/3, HTTP %s): %s", attempt, status, err)
                if status in (429, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(5 * attempt)
                    continue
                raise

        post_id = str(created["id"])
        post_url = str(created.get("url", ""))

        if use_slug_trick:
            # Immediately restore exact Persian title while keeping the English SEO URL
            for attempt in range(1, 4):
                try:
                    patched = (
                        self.service.posts()
                        .patch(
                            blogId=self.blog_id,
                            postId=post_id,
                            body={"title": title},
                        )
                        .execute()
                    )
                    post_url = str(patched.get("url") or post_url)
                    break
                except HttpError as err:
                    logger.warning(
                        "Blogger title patch failed (attempt %d/3) for post %s: %s",
                        attempt,
                        post_id,
                        err,
                    )
                    if attempt < 3:
                        time.sleep(3 * attempt)
                    else:
                        raise

        logger.info("Published to Blogger: %s -> %s", title[:50], post_url)
        return post_id, post_url
