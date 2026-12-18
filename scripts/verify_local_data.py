"""Audit all scraped articles in data/local_posts.json for quality, clean text, images, and SEO."""
import json
from collections import Counter
from pathlib import Path
from bs4 import BeautifulSoup

p = Path("data/local_posts.json")
data = json.loads(p.read_text(encoding="utf-8"))
articles = data.get("articles", [])

print(f"Total scraped articles: {len(articles)}")
counts = Counter(a["section_label"] for a in articles)
print("\nCounts by section:")
for sec, cnt in counts.items():
    print(f"  - {sec}: {cnt}")

print("\nDetailed audit per article:")
for idx, a in enumerate(articles, start=1):
    soup = BeautifulSoup(a["formatted_html"], "lxml")
    paras = soup.select(".news-article-body p")
    headings = soup.select(".news-article-body h2, .news-article-body h3")
    bolds = soup.select(".news-article-body strong, .news-article-body b")
    imgs = soup.select("img")
    print(f"\n[{idx:02d}] [{a['section_label']}] {a['title']}")
    print(f"     Source : {a['source_name']} | {a['url']}")
    print(f"     Slug   : {a['seo_permalink']} ({len(a['seo_permalink'])} chars)")
    print(f"     Desc   : {a['search_description']} ({len(a['search_description'])} chars)")
    print(f"     Labels : {a['blogger_labels']}")
    print(f"     Image  : {a['final_image_url']} ({a['image_dimensions']}, {a['image_size_kb']} KB)")
    print(f"     Body   : {len(paras)} paras, {len(headings)} headings, {len(bolds)} bolds, {len(imgs)} imgs, {len(a['plain_text'])} chars")
    if paras:
        print(f"     Lead   : {paras[0].get_text(' ', strip=True)[:110]}...")
