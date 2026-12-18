from html import escape
from urllib.parse import quote
from src.models import ScrapedArticle


def format_post_html(article: ScrapedArticle) -> str:
    """
    Build clean, responsive, justified, SEO-friendly RTL HTML for a Blogger post:
      1. High-resolution, optimized featured image with alt & optional caption
      2. Clean justified Persian article body preserving bolds, headings, and quotes
      3. Related Tags (برچسب‌های مرتبط) linked to Blogger label archives
      4. News Source attribution box (منبع خبر)
    """
    parts: list[str] = []

    # 1. Featured HD Image (first <img> in post automatically becomes Blogger featuredImage)
    img_url = article.final_image_url or article.lead_image_url
    if img_url:
        alt_text = escape(article.title, quote=True)
        caption_html = ""
        cap = (article.lead_image_caption or "").strip()
        if cap and cap != article.title and len(cap) <= 180:
            caption_html = f'<figcaption class="news-lead-caption">{escape(cap)}</figcaption>'
        parts.append(
            f'<figure class="news-lead-figure">'
            f'<img src="{escape(img_url, quote=True)}" alt="{alt_text}" loading="eager" decoding="async" />'
            f'{caption_html}'
            f'</figure>'
        )

    # 2. Clean Justified RTL Body Content
    parts.append(
        f'<div class="news-article-body" dir="rtl">\n'
        f'{article.body_html}\n'
        f'</div>'
    )

    # 3. Bottom Meta Footer: برچسب‌های مرتبط + منبع خبر
    footer_blocks: list[str] = []

    # Related tags (all Blogger labels cleanly linked to /search/label/<tag>)
    display_tags = article.blogger_labels or ([article.section_label] + article.tags)
    if display_tags:
        tag_links = []
        for tag in display_tags:
            encoded = quote(tag, safe="")
            tag_links.append(
                f'<a class="news-tag-chip" href="/search/label/{encoded}" rel="tag">#{escape(tag)}</a>'
            )
        footer_blocks.append(
            '<div class="news-related-tags-box">'
            '<span class="news-meta-label">برچسب‌های مرتبط:</span>'
            f'<div class="news-tag-list">{" ".join(tag_links)}</div>'
            '</div>'
        )

    # News source attribution
    footer_blocks.append(
        '<div class="news-source-box">'
        '<span class="news-meta-label">منبع خبر:</span> '
        f'<a class="news-source-link" href="{escape(article.url, quote=True)}" '
        f'target="_blank" rel="noopener noreferrer nofollow">{escape(article.source_name)}</a>'
        '</div>'
    )

    parts.append(
        '<div class="news-meta-footer" dir="rtl">\n'
        + "\n".join(footer_blocks)
        + "\n</div>"
    )

    return "\n".join(parts)
