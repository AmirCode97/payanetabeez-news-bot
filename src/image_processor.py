import hashlib
import io
import logging
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageOps

from src.config import (
    GITHUB_BRANCH,
    GITHUB_REPOSITORY,
    IMAGE_HOST_MODE,
    IMAGE_INITIAL_QUALITY,
    IMAGE_MAX_WIDTH,
    IMAGE_MIN_QUALITY,
    IMAGE_TARGET_MAX_KB,
    LOCAL_IMAGES_DIR,
    MEDIA_DIR,
)
from src.models import ScrapedArticle
from src.scrapers.http_client import http_client

logger = logging.getLogger(__name__)


def _optimize_image_bytes(raw_bytes: bytes) -> tuple[bytes, int, int]:
    """
    Convert any source image (WebP, PNG, JPEG, etc.) into a crisp, high-resolution,
    lightweight progressive JPEG optimized for fast loading in Blogger.
    """
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img)

        # Handle transparency cleanly on white background
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")

        w, h = img.size
        # Downscale cleanly if wider than IMAGE_MAX_WIDTH (never upscale small photos)
        if w > IMAGE_MAX_WIDTH:
            new_h = max(1, int(h * (IMAGE_MAX_WIDTH / w)))
            img = img.resize((IMAGE_MAX_WIDTH, new_h), Image.Resampling.LANCZOS)
            w, h = img.size

        # Step quality down gently until within target lightweight size
        quality = IMAGE_INITIAL_QUALITY
        best_bytes = b""
        while quality >= IMAGE_MIN_QUALITY:
            buf = io.BytesIO()
            img.save(
                buf,
                format="JPEG",
                quality=quality,
                optimize=True,
                progressive=True,
                subsampling="4:2:0",
            )
            best_bytes = buf.getvalue()
            if len(best_bytes) <= IMAGE_TARGET_MAX_KB * 1024:
                break
            quality -= 5

        return best_bytes, w, h


def process_article_image(article: ScrapedArticle, host_mode: str | None = None) -> ScrapedArticle:
    """Download, optimize, and store/assign the article's featured image."""
    mode = (host_mode or IMAGE_HOST_MODE or "local").lower()
    src_url = article.lead_image_url.strip()

    if not src_url:
        return article

    if mode == "source":
        article.final_image_url = src_url
        return article

    try:
        raw = http_client.get_bytes(src_url, referer=article.url)
        opt_bytes, w, h = _optimize_image_bytes(raw)
        if w < 200 or h < 120:
            logger.warning("Image too small (%dx%d) for %s, keeping source URL", w, h, article.url)
            article.final_image_url = src_url
            return article

        url_hash = hashlib.sha256(f"{article.url}|{src_url}".encode("utf-8")).hexdigest()[:16]
        filename = f"{article.source_key}_{url_hash}.jpg"

        if mode == "github":
            now = datetime.now(timezone.utc)
            rel_dir = Path(f"{now.year:04d}") / f"{now.month:02d}"
            out_dir = MEDIA_DIR / rel_dir
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / filename
            out_path.write_bytes(opt_bytes)
            article.local_image_path = str(out_path)
            if GITHUB_REPOSITORY:
                rel_posix = f"media/{now.year:04d}/{now.month:02d}/{filename}"
                article.final_image_url = (
                    f"https://raw.githubusercontent.com/{GITHUB_REPOSITORY}/{GITHUB_BRANCH}/{rel_posix}"
                )
            else:
                logger.warning("GITHUB_REPOSITORY not set; falling back to source image URL.")
                article.final_image_url = src_url
        else:
            # Local preview mode
            LOCAL_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
            out_path = LOCAL_IMAGES_DIR / filename
            out_path.write_bytes(opt_bytes)
            article.local_image_path = str(out_path)
            article.final_image_url = f"/images/{filename}"

        article.image_size_kb = round(len(opt_bytes) / 1024.0, 1)
        article.image_dimensions = f"{w}x{h}"
        logger.info(
            "Optimized image for '%s': %s (%.1f KB)",
            article.title[:40],
            article.image_dimensions,
            article.image_size_kb,
        )
    except Exception as exc:
        logger.warning("Could not optimize image %s: %s (falling back to source URL)", src_url, exc)
        article.final_image_url = src_url

    return article
