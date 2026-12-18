import os
from pathlib import Path
from dotenv import load_dotenv
from src.models import SourceConfig

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DATA_DIR = ROOT_DIR / "data"
MEDIA_DIR = ROOT_DIR / "media"
LOCAL_IMAGES_DIR = DATA_DIR / "images"
PUBLISHED_STATE_PATH = DATA_DIR / "published.json"
PENDING_QUEUE_PATH = DATA_DIR / "pending_publish.json"
LOCAL_POSTS_PATH = DATA_DIR / "local_posts.json"

BLOGGER_BLOG_ID = os.getenv("BLOGGER_BLOG_ID", "5408196013254130594").strip()
BLOGGER_BLOG_URL = os.getenv("BLOGGER_BLOG_URL", "https://payanetabeez.blogspot.com").rstrip("/")

BLOGGER_CLIENT_ID = os.getenv("BLOGGER_CLIENT_ID", "").strip()
BLOGGER_CLIENT_SECRET = os.getenv("BLOGGER_CLIENT_SECRET", "").strip()
BLOGGER_REFRESH_TOKEN = os.getenv("BLOGGER_REFRESH_TOKEN", "").strip()

IMAGE_HOST_MODE = os.getenv("IMAGE_HOST_MODE", "local").strip().lower()
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip()

PUBLISH_DELAY_SECONDS = float(os.getenv("PUBLISH_DELAY_SECONDS", "6"))
DRY_RUN = os.getenv("DRY_RUN", "false").strip().lower() in ("1", "true", "yes")

REQUEST_TIMEOUT = 25
IMAGE_MAX_WIDTH = 1200
IMAGE_TARGET_MAX_KB = 180
IMAGE_INITIAL_QUALITY = 85
IMAGE_MIN_QUALITY = 62

# Exact 7 sections mapped to Blogger navigation labels & source URLs
SOURCES = [
    SourceConfig(
        key="human_rights",
        section_label="حقوق بشر",
        source_type="iranhrs",
        source_name="کانون حقوق بشر ایران",
        source_home="https://iranhrs.org/",
        category_url="https://iranhrs.org/category/%d8%ad%d9%82%d9%88%d9%82-%d8%a8%d8%b4%d8%b1-%d8%af%d8%b1-%d8%a7%db%8c%d8%b1%d8%a7%d9%86/",
        rss_url="https://iranhrs.org/category/%d8%ad%d9%82%d9%88%d9%82-%d8%a8%d8%b4%d8%b1-%d8%af%d8%b1-%d8%a7%db%8c%d8%b1%d8%a7%d9%86/feed/",
        count=2,
        slug_prefix="human-rights",
    ),
    SourceConfig(
        key="special_report",
        section_label="گزارش ویژه",
        source_type="iranhrs",
        source_name="کانون حقوق بشر ایران",
        source_home="https://iranhrs.org/",
        category_url="https://iranhrs.org/category/%da%af%d8%b2%d8%a7%d8%b1%d8%b4-%d9%88%db%8c%da%98%d9%87/",
        rss_url="https://iranhrs.org/category/%da%af%d8%b2%d8%a7%d8%b1%d8%b4-%d9%88%db%8c%da%98%d9%87/feed/",
        count=1,
        slug_prefix="special-report",
    ),
    SourceConfig(
        key="prisoners",
        section_label="وضعیت زندانیان",
        source_type="hra",
        source_name="خبرگزاری هرانا",
        source_home="https://www.hra-news.org/",
        category_url="https://www.hra-news.org/category/prisoners/",
        rss_url="https://www.hra-news.org/category/prisoners/feed/",
        count=3,
        slug_prefix="prisoners-status",
    ),
    SourceConfig(
        key="execution",
        section_label="اعدام",
        source_type="hra",
        source_name="خبرگزاری هرانا",
        source_home="https://www.hra-news.org/",
        category_url="https://www.hra-news.org/category/execution/",
        rss_url="https://www.hra-news.org/category/execution/feed/",
        count=2,
        slug_prefix="execution-iran",
    ),
    SourceConfig(
        key="detention",
        section_label="بازداشت",
        source_type="hengaw",
        source_name="سازمان حقوق بشری هه‌نگاو",
        source_home="https://hengaw.org/fa",
        category_url="https://hengaw.org/fa/detention",
        rss_url=None,
        count=3,
        slug_prefix="detention-iran",
    ),
    SourceConfig(
        key="labor",
        section_label="کارگران",
        source_type="hra",
        source_name="خبرگزاری هرانا",
        source_home="https://www.hra-news.org/",
        category_url="https://www.hra-news.org/category/labor/",
        rss_url="https://www.hra-news.org/category/labor/feed/",
        count=3,
        slug_prefix="workers-labor",
    ),
    SourceConfig(
        key="international",
        section_label="بین‌الملل",
        source_type="radiofarda",
        source_name="رادیو فردا",
        source_home="https://www.radiofarda.com/",
        category_url="https://www.radiofarda.com/Iran-politics",
        rss_url=None,
        count=3,
        slug_prefix="iran-politics",
    ),
]

# Menu labels matching Blogger theme navigation
BLOG_NAV_LABELS = [
    "حقوق بشر",
    "گزارش ویژه",
    "وضعیت زندانیان",
    "اعدام",
    "بازداشت",
    "کارگران",
    "بین‌الملل",
    "مقالات و نشریه‌ها",
]
