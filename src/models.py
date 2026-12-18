from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class SourceConfig:
    key: str
    section_label: str         # Primary Blogger label (matches blog menu)
    source_type: str           # 'iranhrs' | 'hra' | 'hengaw' | 'radiofarda'
    source_name: str           # Persian attribution name
    source_home: str           # Source homepage URL
    category_url: str          # Category listing page URL
    count: int                 # Max new articles to fetch per run
    rss_url: Optional[str] = None
    slug_prefix: str = "iran"  # Fallback English prefix for SEO permalink


@dataclass
class ScrapedArticle:
    source_key: str
    section_label: str
    source_name: str
    source_home: str
    url: str
    title: str
    body_html: str             # Clean sanitized inner body HTML
    plain_text: str            # Clean plain text (for SEO summary & dedup)
    published_at: str = ""     # ISO-8601 datetime string
    lead_image_url: str = ""   # Original high-res lead image URL
    lead_image_caption: str = ""
    tags: List[str] = field(default_factory=list)
    source_slug: str = ""      # Original English URL slug if available

    # Populated during processing
    final_image_url: str = ""
    local_image_path: str = ""
    image_size_kb: float = 0.0
    image_dimensions: str = ""
    search_description: str = ""
    seo_permalink: str = ""
    blogger_labels: List[str] = field(default_factory=list)
    formatted_html: str = ""
