"""
Local Preview Server for Payane Tabeez Blogger Theme v10.0 + Scraped News Bot.

Serves:
  - /                                   Homepage (Ticker, Hero Magazine, Post Stream, Sidebar)
  - /search/label/<label>               Category & Tag archive pages
  - /search?q=<query>                   Full-text Persian search
  - /YYYY/MM/<seo-permalink>.html       Single news post + 3-column Related Posts ("مطالب دیگر")
  - /feeds/posts/default                Blogger-compatible JSON feed
  - /feeds/posts/default/-/<label>      Blogger-compatible Label JSON feed
  - /images/<filename>                  Optimized lightweight HD images from data/images/

Usage:
  1. python -m src.main --mode local
  2. python local_server.py
  3. Open http://127.0.0.1:8080 in your browser
"""

import argparse
import json
import mimetypes
import re
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import jdatetime

from src.config import LOCAL_IMAGES_DIR, LOCAL_POSTS_PATH, ROOT_DIR

THEME_XML_PATH = ROOT_DIR / "theme" / "payanetabeez-theme-v10.xml"
LOGO_URL = (
    "https://blogger.googleusercontent.com/img/b/R29vZ2xl/"
    "AVvXsEioAZBJXq3oDDjSYDXZFwBt22mmFO3hrDqfW2cpC98mu_dazeTYji2VFGsMEr5dFXG8sv49_NK8ruTNWWVeWgY6pnBnMw9779hXRidbPzzSnK3M0XLvA1cKeUArsPXb2QLOEvNU6uM0pqg2lbmfGShxxq1Jy9ozCFARvETZGj6cSXvCc94TNXyPTEV81Xwg/"
    "s320/Untitled%20design.png"
)


def extract_theme_css() -> str:
    xml_text = THEME_XML_PATH.read_text(encoding="utf-8")
    m = re.search(r"<b:skin><!\[CDATA\[(.*?)\]\]></b:skin>", xml_text, re.S)
    return m.group(1) if m else ""


def to_jalali_date(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        jdt = jdatetime.date.fromgregorian(year=dt.year, month=dt.month, day=dt.day)
        months = [
            "", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
            "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
        ]
        return f"{jdt.day} {months[jdt.month]} {jdt.year}"
    except Exception:
        return "امروز"


def load_local_posts() -> list[dict]:
    if not LOCAL_POSTS_PATH.exists():
        return []
    data = json.loads(LOCAL_POSTS_PATH.read_text(encoding="utf-8"))
    posts = data.get("articles", [])
    now = datetime.now()
    used_slugs = set()
    for idx, p in enumerate(posts):
        slug = p.get("seo_permalink") or f"news-{idx + 1}"
        base_slug = slug
        n = 2
        while slug in used_slugs:
            slug = f"{base_slug}-{n}"
            n += 1
        used_slugs.add(slug)
        p["local_url"] = f"/{now.year:04d}/{now.month:02d}/{slug}.html"
        p["jalali_date"] = to_jalali_date(p.get("published_at", ""))
    return posts


def build_blogger_feed_json(posts: list[dict], base_url: str) -> dict:
    entries = []
    for idx, p in enumerate(posts):
        labels = p.get("blogger_labels") or [p.get("section_label", "خبر")]
        img = p.get("final_image_url") or p.get("lead_image_url") or ""
        entry = {
            "id": {"$t": f"tag:local-preview,2026:post-{idx + 1}"},
            "published": {"$t": p.get("published_at") or datetime.now().isoformat()},
            "title": {"$t": p.get("title", "")},
            "content": {"$t": p.get("formatted_html", "")},
            "summary": {"$t": p.get("search_description", "")},
            "category": [{"term": lb} for lb in labels],
            "link": [
                {"rel": "alternate", "type": "text/html", "href": p["local_url"]},
            ],
        }
        if img:
            entry["media$thumbnail"] = {"url": img}
        entries.append(entry)
    return {
        "version": "1.0",
        "encoding": "UTF-8",
        "feed": {
            "title": {"$t": "پایان تبعیض برای زنان (پیش‌نمایش لوکال)"},
            "entry": entries,
        },
    }


def render_sidebar(posts: list[dict]) -> str:
    pop_items = []
    for p in posts[:5]:
        img = p.get("final_image_url") or p.get("lead_image_url") or ""
        cat = (p.get("blogger_labels") or [p.get("section_label", "خبر")])[0]
        thumb = (
            f'<img class="pop-img" src="{escape(img)}" alt="{escape(p["title"])}" loading="lazy"/>'
            if img
            else '<div class="pop-img pop-img-placeholder"><i class="fas fa-newspaper"></i></div>'
        )
        pop_items.append(
            f'<div class="pop-item">'
            f'<a class="pop-thumb-link" href="{escape(p["local_url"])}">{thumb}</a>'
            f'<div class="pop-info"><span class="pop-cat">{escape(cat)}</span>'
            f'<a class="pop-title" href="{escape(p["local_url"])}">{escape(p["title"])}</a></div>'
            f'</div>'
        )
    pop_html = "\n".join(pop_items) or '<div class="pop-empty">هنوز مطلبی ثبت نشده است.</div>'

    return f"""
    <aside class="sidebar">
      <div class="sidebar-doc-box popular-box">
        <div class="doc-box-header">
          <div class="doc-box-icon-wrap popular-icon"><i class="fas fa-fire-alt"></i></div>
          <div class="doc-box-title-wrap">
            <h2>پربازدیدترین اخبار</h2>
            <span class="doc-box-subtitle">داغ‌ترین مطالب سایت</span>
          </div>
        </div>
        <div id="popular-sidebar">{pop_html}</div>
      </div>

      <div class="sidebar-doc-box udhr-box">
        <div class="doc-box-header">
          <div class="doc-box-icon-wrap udhr-icon"><i class="fas fa-globe-americas"></i></div>
          <div class="doc-box-title-wrap">
            <h2>اعلامیه جهانی حقوق بشر</h2>
            <span class="doc-box-subtitle">مصوب ۱۹۴۸ سازمان ملل متحد</span>
          </div>
        </div>
        <div class="doc-content-scroll">
          <ul>
            <li><a class="doc-item-link" href="#udhr"><span class="doc-item-icon"><i class="fas fa-scroll"></i></span><span class="doc-item-text"><strong>ماده ۱ تا ۳۰:</strong> متن کامل در نسخه بلاگر</span><span class="doc-item-arrow"><i class="fas fa-chevron-left"></i></span></a></li>
          </ul>
        </div>
      </div>

      <div class="sidebar-doc-box sdg-box">
        <div class="doc-box-header">
          <div class="doc-box-icon-wrap sdg-icon"><i class="fas fa-leaf"></i></div>
          <div class="doc-box-title-wrap">
            <h2>اهداف سند ۲۰۳۰ یونسکو</h2>
            <span class="doc-box-subtitle">توسعه پایدار — ۱۷ هدف جهانی</span>
          </div>
        </div>
        <div class="sdg-goals-grid">
          <span class="sdg-goal-btn" style="--sdg-color:#e5243b;" title="هدف ۱: بدون فقر">۱</span>
          <span class="sdg-goal-btn" style="--sdg-color:#dda63a;" title="هدف ۲: بدون گرسنگی">۲</span>
          <span class="sdg-goal-btn" style="--sdg-color:#4c9f38;" title="هدف ۳: سلامت">۳</span>
          <span class="sdg-goal-btn" style="--sdg-color:#c5192d;" title="هدف ۴: آموزش">۴</span>
          <span class="sdg-goal-btn" style="--sdg-color:#ff3a21;" title="هدف ۵: برابری جنسیتی">۵</span>
          <span class="sdg-goal-btn" style="--sdg-color:#26bde2;" title="هدف ۶: آب پاک">۶</span>
          <span class="sdg-goal-btn" style="--sdg-color:#fcc30b;" title="هدف ۷: انرژی پاک">۷</span>
          <span class="sdg-goal-btn" style="--sdg-color:#a21942;" title="هدف ۸: کار شایسته">۸</span>
          <span class="sdg-goal-btn" style="--sdg-color:#fd6925;" title="هدف ۹: صنعت">۹</span>
          <span class="sdg-goal-btn" style="--sdg-color:#dd1367;" title="هدف ۱۰: کاهش نابرابری">۱۰</span>
          <span class="sdg-goal-btn" style="--sdg-color:#fd9d24;" title="هدف ۱۱: شهرهای پایدار">۱۱</span>
          <span class="sdg-goal-btn" style="--sdg-color:#bf8b2e;" title="هدف ۱۲: تولید پایدار">۱۲</span>
          <span class="sdg-goal-btn" style="--sdg-color:#3f7e44;" title="هدف ۱۳: اقلیم">۱۳</span>
          <span class="sdg-goal-btn" style="--sdg-color:#0a97d9;" title="هدف ۱۴: اقیانوس‌ها">۱۴</span>
          <span class="sdg-goal-btn" style="--sdg-color:#56c02b;" title="هدف ۱۵: زندگی روی زمین">۱۵</span>
          <span class="sdg-goal-btn" style="--sdg-color:#00689d;" title="هدف ۱۶: صلح و عدالت">۱۶</span>
          <span class="sdg-goal-btn" style="--sdg-color:#19486a;" title="هدف ۱۷: مشارکت جهانی">۱۷</span>
        </div>
      </div>
    </aside>
    """


def render_page_shell(
    title: str,
    description: str,
    main_html: str,
    all_posts: list[dict],
    is_homepage: bool = False,
) -> str:
    theme_css = extract_theme_css()
    hero_block = ""
    if is_homepage:
        hero_block = """
        <div class="flash-news-container">
          <div class="flash-wrapper">
            <div class="flash-label"><i class="fas fa-circle" style="font-size:9px;"></i> خبر فوری</div>
            <div class="flash-ticker">
              <marquee direction="right" onmouseout="this.start();" onmouseover="this.stop();" scrollamount="5">
                <span id="dynamic-ticker">در حال دریافت آخرین اخبار...</span>
              </marquee>
            </div>
          </div>
        </div>
        <div class="hero-news" id="hero-magazine"></div>
        """

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>{escape(title)} | پایان تبعیض برای زنان</title>
  <meta name="description" content="{escape(description)}"/>
  <link rel="preconnect" href="https://fonts.googleapis.com"/>
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>
  <link href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet"/>
  <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet"/>
  <script>
    (function() {{
      var savedTheme = localStorage.getItem('payanetabeez_theme');
      if (savedTheme === 'light-mode') document.documentElement.classList.add('light-mode');
      else document.documentElement.classList.add('dark-mode');
    }})();
  </script>
  <style>
{theme_css}
  .local-preview-banner {{
    background: linear-gradient(90deg, #0f172a, #1e3a8a);
    color: #f8fafc;
    font-size: 12.5px;
    padding: 7px 16px;
    text-align: center;
    border-bottom: 1px solid rgba(255,255,255,0.12);
  }}
  .seo-inspector-card {{
    background: var(--bg-surface-alt);
    border: 1px dashed var(--color-primary);
    border-radius: 10px;
    padding: 16px 20px;
    margin-bottom: 24px;
    font-size: 13px;
  }}
  .seo-inspector-card h4 {{
    margin: 0 0 10px 0;
    font-size: 14px;
    color: var(--color-primary);
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .seo-row {{ margin-bottom: 6px; line-height: 1.7; }}
  .seo-row code {{
    background: var(--bg-input);
    padding: 2px 8px;
    border-radius: 4px;
    direction: ltr;
    display: inline-block;
    font-size: 12px;
  }}
  </style>
</head>
<body>
  <div class="local-preview-banner">
    <i class="fas fa-flask" style="margin-left:6px;color:#38bdf8;"></i>
    <strong>حالت پیش‌نمایش لوکال (تست واقعی ربات)</strong> — مجموعاً <strong>{len(all_posts)}</strong> خبر واقعی از ۷ منبع دریافت و بهینه‌سازی شده است.
  </div>

  <div class="top-bar">
    <div class="container">
      <div class="top-bar-inner d-flex justify-content-between align-items-center">
        <div class="top-date">
          <i class="far fa-calendar-alt"></i> <span id="current-date-fa"></span>
          <span style="margin:0 8px; color:var(--border-strong);">|</span>
          <span dir="ltr" id="current-date-en" style="font-family:Arial, sans-serif; font-size:12px;"></span>
        </div>
        <div style="font-size:12px;color:#94a3b8;">Local Preview Server</div>
      </div>
    </div>
  </div>

  <header class="site-header">
    <div class="container d-flex justify-content-between align-items-center">
      <div class="site-slogan-right">پایان تبعیض برای زنان</div>
      <div class="site-brand">
        <a href="/"><img alt="پایان تبعیض برای زنان" src="{LOGO_URL}"/></a>
      </div>
    </div>
  </header>

  <nav class="nav-wrapper" id="sticky-nav">
    <div class="container">
      <div class="nav-inner">
        <ul class="main-menu" id="main-menu-list">
          <li><a href="/"><i class="fas fa-home" style="margin-left:5px;"></i> صفحه اصلی</a></li>
          <li><a href="/search/label/{quote('حقوق بشر', safe='')}">حقوق بشر</a></li>
          <li><a href="/search/label/{quote('گزارش ویژه', safe='')}">گزارش ویژه</a></li>
          <li><a href="/search/label/{quote('وضعیت زندانیان', safe='')}">وضعیت زندانیان</a></li>
          <li><a href="/search/label/{quote('اعدام', safe='')}">اعدام</a></li>
          <li><a href="/search/label/{quote('بازداشت', safe='')}">بازداشت</a></li>
          <li><a href="/search/label/{quote('کارگران', safe='')}">کارگران</a></li>
          <li><a href="/search/label/{quote('بین‌الملل', safe='')}">بین‌الملل</a></li>
          <li><a href="/search/label/{quote('مقالات و نشریه‌ها', safe='')}">مقالات و نشریه‌ها</a></li>
        </ul>
        <div class="nav-actions">
          <form action="/search" class="search-form" method="get">
            <button type="submit"><i class="fas fa-search"></i></button>
            <input name="q" placeholder="جستجو در اخبار..." type="text"/>
          </form>
          <div class="theme-switch" id="themeBtn" title="تغییر پوسته شب و روز">
            <i class="fas fa-moon"></i>
          </div>
        </div>
      </div>
    </div>
  </nav>

  <div class="container" style="margin-top:24px;">
    {hero_block}
    <div class="main-wrapper">
      <main class="content-area">
        {main_html}
      </main>
      {render_sidebar(all_posts)}
    </div>
  </div>

  <footer class="mega-footer">
    <div class="container">
      <div class="footer-top-grid">
        <div class="foot-col">
          <h3>درباره پایان تبعیض برای زنان</h3>
          <p class="foot-about-text">پایان تبعیض برای زنان یک پایگاه مستقل خبری، تحلیلی و حقوق بشری است.</p>
        </div>
        <div class="foot-col">
          <h3>پرونده‌های ویژه</h3>
          <ul class="foot-links">
            <li><a href="/search/label/{quote('حقوق بشر', safe='')}">گزارش‌های حقوق بشر</a></li>
            <li><a href="/search/label/{quote('گزارش ویژه', safe='')}">گزارش‌های ویژه</a></li>
            <li><a href="/search/label/{quote('وضعیت زندانیان', safe='')}">اخبار زندانیان سیاسی</a></li>
            <li><a href="/search/label/{quote('اعدام', safe='')}">گزارش احکام اعدام</a></li>
            <li><a href="/search/label/{quote('بازداشت', safe='')}">بازداشت‌شدگان اخیر</a></li>
            <li><a href="/search/label/{quote('کارگران', safe='')}">اخبار کارگران</a></li>
            <li><a href="/search/label/{quote('بین‌الملل', safe='')}">اخبار بین‌الملل</a></li>
          </ul>
        </div>
        <div class="foot-col">
          <h3>دسترسی سریع</h3>
          <ul class="foot-links">
            <li><a href="/">صفحه اصلی سایت</a></li>
          </ul>
        </div>
        <div class="foot-col" style="text-align:center;">
          <img alt="پایان تبعیض برای زنان" src="{LOGO_URL}" style="height:120px;width:auto;margin:0 auto 12px;border-radius:10px;"/>
          <p style="color:#d1d5db;font-size:15px;font-weight:700;">آگاهی‌بخشی و حقوق بشر</p>
        </div>
      </div>
    </div>
    <div class="footer-bottom">
      <div class="container">پیش‌نمایش لوکال قالب نسخه ۱۰ — پایان تبعیض برای زنان</div>
    </div>
  </footer>

  <script>
    document.addEventListener('DOMContentLoaded', function() {{
      var themeBtn = document.getElementById('themeBtn');
      var htmlEl = document.documentElement;
      if (themeBtn) {{
        var icon = themeBtn.querySelector('i');
        function updateIcon(isLight) {{
          icon.className = isLight ? 'fas fa-sun' : 'fas fa-moon';
          htmlEl.classList.toggle('light-mode', isLight);
          htmlEl.classList.toggle('dark-mode', !isLight);
        }}
        updateIcon(htmlEl.classList.contains('light-mode'));
        themeBtn.addEventListener('click', function() {{
          var isLight = htmlEl.classList.contains('light-mode');
          localStorage.setItem('payanetabeez_theme', isLight ? 'dark-mode' : 'light-mode');
          updateIcon(!isLight);
        }});
      }}

      var currentPath = decodeURIComponent(window.location.pathname || '/');
      document.querySelectorAll('#main-menu-list a').forEach(function(a) {{
        var href = decodeURIComponent(a.getAttribute('href') || '');
        if ((currentPath === '/' && href === '/') || (href !== '/' && currentPath.indexOf(href) === 0)) {{
          a.classList.add('active-menu-link');
        }}
      }});

      var now = new Date();
      var fa = document.getElementById('current-date-fa');
      var en = document.getElementById('current-date-en');
      if (fa) fa.innerText = new Intl.DateTimeFormat('fa-IR', {{ weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' }}).format(now);
      if (en) en.innerText = new Intl.DateTimeFormat('en-US', {{ year: 'numeric', month: 'long', day: 'numeric' }}).format(now);

      function esc(s) {{ return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }}
      function postLink(p) {{ var a = (p.link||[]).find(function(x){{return x.rel==='alternate';}}); return a ? a.href : '#'; }}
      function postImg(p) {{ return (p.media$thumbnail && p.media$thumbnail.url) || ''; }}

      if (document.getElementById('hero-magazine')) {{
        fetch('/feeds/posts/default?alt=json&max-results=40')
          .then(function(r){{ return r.json(); }})
          .then(function(data) {{
            var posts = (data.feed && data.feed.entry) || [];
            var tickerEl = document.getElementById('dynamic-ticker');
            if (tickerEl && posts.length) {{
              tickerEl.innerHTML = posts.slice(0, 15).map(function(p) {{
                return '<a href="' + esc(postLink(p)) + '">' + esc(p.title.$t) + '</a> <span style="margin:0 10px;color:var(--color-accent);">&#9632;</span> ';
              }}).join('');
            }}
            var heroEl = document.getElementById('hero-magazine');
            var heroHtml = '';
            for (var i = 0; i < Math.min(3, posts.length); i++) {{
              var p = posts[i];
              var cat = (p.category && p.category[0]) ? p.category[0].term : 'خبر';
              var cls = i === 0 ? 'hero-card main' : 'hero-card side';
              heroHtml += '<a href="' + esc(postLink(p)) + '" class="' + cls + '">' +
                '<img src="' + esc(postImg(p)) + '" alt="' + esc(p.title.$t) + '"/>' +
                '<div class="hero-overlay"><span class="hero-cat">' + esc(cat) + '</span><h3 class="hero-title">' + esc(p.title.$t) + '</h3></div></a>';
            }}
            heroEl.innerHTML = heroHtml;
          }});
      }}

      var relWidget = document.getElementById('related-posts-widget');
      var relGrid = document.getElementById('related-posts-grid');
      if (relWidget && relGrid) {{
        var currentUrl = relWidget.getAttribute('data-current-url') || window.location.pathname;
        var labels = Array.from(document.querySelectorAll('#blogger-post-labels a[data-label-name]')).map(function(el) {{
          return el.getAttribute('data-label-name');
        }});
        var urls = labels.slice(0, 3).map(function(lb) {{
          return '/feeds/posts/default/-/' + encodeURIComponent(lb) + '?alt=json&max-results=8';
        }});
        urls.push('/feeds/posts/default?alt=json&max-results=12');
        Promise.all(urls.map(function(u){{ return fetch(u).then(function(r){{return r.json();}}).catch(function(){{return null;}}); }}))
          .then(function(resList) {{
            var map = {{}};
            resList.forEach(function(d, idx) {{
              ((d && d.feed && d.feed.entry) || []).forEach(function(p) {{
                var l = postLink(p);
                if (!l || l === currentUrl) return;
                if (!map[l]) {{
                  var pCats = (p.category || []).map(function(c){{ return c.term; }});
                  var overlap = labels.filter(function(lb){{ return pCats.indexOf(lb) !== -1; }}).length;
                  map[l] = {{ post: p, link: l, score: overlap * 10 + (idx < labels.length ? 3 : 0) }};
                }}
              }});
            }});
            var top3 = Object.values(map).sort(function(a,b){{ return b.score - a.score; }}).slice(0, 3);
            relGrid.innerHTML = top3.map(function(item) {{
              var p = item.post;
              var cat = (p.category && p.category[0]) ? p.category[0].term : 'خبر';
              var dt = p.published ? new Date(p.published.$t).toLocaleDateString('fa-IR') : '';
              return '<a class="related-card" href="' + esc(item.link) + '">' +
                '<div class="related-card-thumb"><img src="' + esc(postImg(p)) + '" alt="' + esc(p.title.$t) + '"/><span class="related-card-cat">' + esc(cat) + '</span></div>' +
                '<div class="related-card-body"><h4 class="related-card-title">' + esc(p.title.$t) + '</h4>' +
                (dt ? '<div class="related-card-meta"><i class="far fa-calendar-alt"></i> ' + esc(dt) + '</div>' : '') + '</div></a>';
            }}).join('');
          }});
      }}
    }});
  </script>
</body>
</html>"""


def render_archive_cards(posts: list[dict], heading: str, skip_first_three: bool = False) -> str:
    stream_posts = posts[3:] if (skip_first_three and len(posts) > 3) else posts
    if not stream_posts:
        return (
            f'<div class="block-heading"><h2><i class="far fa-newspaper" style="color:var(--color-primary);"></i> {escape(heading)}</h2></div>'
            '<div style="background:var(--bg-surface);border:1px solid var(--border-light);border-radius:10px;padding:30px;text-align:center;color:var(--text-muted);">مطلبی در این بخش یافت نشد.</div>'
        )
    cards = []
    for p in stream_posts:
        img = p.get("final_image_url") or p.get("lead_image_url") or ""
        cat = (p.get("blogger_labels") or [p.get("section_label", "خبر")])[0]
        img_html = (
            f'<img src="{escape(img)}" alt="{escape(p["title"])}" loading="lazy"/>'
            if img
            else '<div style="width:100%;height:100%;background:#222;display:flex;align-items:center;justify-content:center;color:#666;font-size:28px;"><i class="fas fa-newspaper"></i></div>'
        )
        cards.append(
            f'<article class="article-card">'
            f'<a class="article-thumb" href="{escape(p["local_url"])}">{img_html}<span class="article-cat-badge">{escape(cat)}</span></a>'
            f'<div class="article-body">'
            f'<div class="article-meta"><span><i class="far fa-clock"></i> {escape(p["jalali_date"])}</span><span><i class="fas fa-rss"></i> {escape(p.get("source_name", ""))}</span></div>'
            f'<h3 class="article-title"><a href="{escape(p["local_url"])}">{escape(p["title"])}</a></h3>'
            f'<div class="article-excerpt">{escape(p.get("search_description", ""))}</div>'
            f'<div class="article-footer"><a class="read-more-btn" href="{escape(p["local_url"])}">ادامه خبر <i class="fas fa-angle-left"></i></a></div>'
            f'</div></article>'
        )
    return (
        f'<div class="block-heading"><h2><i class="far fa-newspaper" style="color:var(--color-primary);"></i> {escape(heading)}</h2></div>'
        f'<div class="post-stream">{"".join(cards)}</div>'
    )


def render_single_post(post: dict) -> str:
    labels = post.get("blogger_labels") or [post.get("section_label", "خبر")]
    primary_cat = labels[0]
    label_pills = "".join(
        f'<a class="tag-pill" data-label-name="{escape(lb)}" href="/search/label/{quote(lb, safe="")}" rel="tag">{escape(lb)}</a>'
        for lb in labels
    )
    desc = post.get("search_description", "")
    seo_inspector = f"""
    <div class="seo-inspector-card">
      <h4><i class="fas fa-search-plus"></i> بررسی سئو و بهینه‌سازی ربات (فقط در حالت لوکال)</h4>
      <div class="seo-row"><strong>Permalink (آدرس سئو):</strong> <code>{escape(post["local_url"])}</code></div>
      <div class="seo-row"><strong>Search Description ({len(desc)} کاراکتر):</strong> {escape(desc)}</div>
      <div class="seo-row"><strong>تصویر بهینه‌شده:</strong> <code>{escape(post.get("image_dimensions", "N/A"))} • {post.get("image_size_kb", 0)} KB</code></div>
      <div class="seo-row"><strong>برچسب‌های بلاگر:</strong> {escape(" | ".join(labels))}</div>
    </div>
    """

    return f"""
    {seo_inspector}
    <article class="single-post-area">
      <header class="single-header">
        <div class="single-category">
          <i class="fas fa-folder-open"></i>
          <a href="/search/label/{quote(primary_cat, safe='')}">{escape(primary_cat)}</a>
        </div>
        <h1 class="single-h1">{escape(post["title"])}</h1>
        <div class="single-header-meta">
          <span><i class="far fa-calendar-alt"></i> تاریخ انتشار: {escape(post["jalali_date"])}</span>
          <span><i class="fas fa-newspaper"></i> منبع: {escape(post.get("source_name", ""))}</span>
        </div>
      </header>
      <div class="post-body-content" id="post-body">
        {post.get("formatted_html", "")}
      </div>
      <div class="post-tags-container" id="blogger-post-labels">
        <i class="fas fa-tags" style="color:var(--color-primary);font-size:16px;"></i>
        <strong>دسته‌بندی و برچسب‌ها:</strong>
        {label_pills}
      </div>
    </article>

    <section aria-label="مطالب دیگر" class="related-posts-section" data-current-url="{escape(post['local_url'])}" id="related-posts-widget">
      <div class="related-posts-header">
        <h3><i class="fas fa-layer-group"></i> مطالب دیگر</h3>
      </div>
      <div class="related-posts-grid" id="related-posts-grid">
        <div style="grid-column:1/-1;text-align:center;padding:24px;color:var(--text-muted);">در حال بارگذاری مطالب مرتبط...</div>
      </div>
    </section>

    <div class="author-profile-box">
      <img alt="پایان تبعیض برای زنان" class="author-avatar" src="{LOGO_URL}"/>
      <div class="author-info">
        <p dir="ltr" style="text-align:right;">
          <a href="https://deutsch.bashariyat.org/" target="_blank" rel="noopener noreferrer">Mitglied Vereinigung zur Verteidigung der Menschenrechte im Iran VVMIran e.V</a>
          <br/><span dir="rtl">عضو کانون دفاع از حقوق بشر در ایران</span>
        </p>
      </div>
    </div>
    """


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        print(f"[PREVIEW] {self.address_string()} - {format % args}")

    def _send(self, content: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        qs = parse_qs(parsed.query)
        posts = load_local_posts()

        # 1. Serve optimized local images
        if path.startswith("/images/"):
            fname = Path(path).name
            fpath = LOCAL_IMAGES_DIR / fname
            if fpath.is_file():
                mime = mimetypes.guess_type(str(fpath))[0] or "image/jpeg"
                self._send(fpath.read_bytes(), mime)
                return
            self._send(b"Not found", "text/plain; charset=utf-8", 404)
            return

        # 2. Blogger-compatible JSON Feeds (powers Hero, Ticker, and 3-column Related Posts)
        if path == "/feeds/posts/default":
            feed = build_blogger_feed_json(posts, "")
            self._send(json.dumps(feed, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
            return

        if path.startswith("/feeds/posts/default/-/"):
            label = path[len("/feeds/posts/default/-/"):].strip("/")
            filtered = [p for p in posts if label in (p.get("blogger_labels") or [p.get("section_label")])]
            feed = build_blogger_feed_json(filtered, "")
            self._send(json.dumps(feed, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
            return

        # 3. Homepage
        if path in ("", "/"):
            main_html = render_archive_cards(posts, "آخرین اخبار و گزارش‌ها", skip_first_three=True)
            html = render_page_shell("صفحه اصلی", "پایان تبعیض برای زنان — پیش‌نمایش لوکال", main_html, posts, is_homepage=True)
            self._send(html.encode("utf-8"), "text/html; charset=utf-8")
            return

        # 4. Label / Category archive (/search/label/<label>)
        if path.startswith("/search/label/"):
            label = path[len("/search/label/"):].strip("/")
            filtered = [p for p in posts if label in (p.get("blogger_labels") or [p.get("section_label")])]
            main_html = render_archive_cards(filtered, f"بخش: {label}", skip_first_three=False)
            html = render_page_shell(f"بخش: {label}", f"اخبار بخش {label}", main_html, posts, is_homepage=False)
            self._send(html.encode("utf-8"), "text/html; charset=utf-8")
            return

        # 5. Search (/search?q=...)
        if path == "/search":
            q = (qs.get("q") or [""])[0].strip()
            filtered = [
                p for p in posts
                if q and (q in p.get("title", "") or q in p.get("plain_text", "") or any(q in lb for lb in p.get("blogger_labels", [])))
            ]
            main_html = render_archive_cards(filtered, f"نتایج جستجو: {q}", skip_first_three=False)
            html = render_page_shell(f"جستجو: {q}", f"نتایج جستجو برای {q}", main_html, posts, is_homepage=False)
            self._send(html.encode("utf-8"), "text/html; charset=utf-8")
            return

        # 6. Single post page (/YYYY/MM/<slug>.html)
        for p in posts:
            if p["local_url"] == path:
                main_html = render_single_post(p)
                html = render_page_shell(p["title"], p.get("search_description", ""), main_html, posts, is_homepage=False)
                self._send(html.encode("utf-8"), "text/html; charset=utf-8")
                return

        self._send("صفحه یافت نشد (404)".encode("utf-8"), "text/plain; charset=utf-8", 404)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local Blogger preview server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    posts = load_local_posts()
    print("=" * 68)
    print(f"Local Blogger Preview Server running at: http://{args.host}:{args.port}")
    print(f"Loaded {len(posts)} scraped article(s) from {LOCAL_POSTS_PATH}")
    if not posts:
        print("TIP: Run `python -m src.main --mode local` first to scrape real news!")
    print("Press Ctrl+C to stop.")
    print("=" * 68)

    server = ThreadingHTTPServer((args.host, args.port), PreviewHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
