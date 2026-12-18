import json
import re
from typing import Iterable, List, Optional
from bs4 import BeautifulSoup, NavigableString, Tag

ALLOWED_BLOCK_TAGS = {"p", "h2", "h3", "h4", "blockquote", "ul", "ol", "li"}
ALLOWED_INLINE_TAGS = {"strong", "b", "em", "i", "br"}

# Junk phrases that appear inside news agency bodies (social promos, related links, etc.)
JUNK_LINE_PATTERNS = [
    r"را در شبکه[\u200c\s]*های اجتماعی دنبال کنید",
    r"ما را در شبکه[\u200c\s]*های اجتماعی",
    r"در تلگرام.*دنبال کنید",
    r"بیشتر در این باره\s*:",
    r"بیشتر بخوانید\s*:",
    r"همراه شوید",
    r"Embed\s*share",
    r"گزارش[\u200c\s]*ها و اخبار مرتبط",
    r"مطالب مرتبط",
    r"اخبار مرتبط",
    r"ارسال خبر به",
    r"تگ[\u200c\s]*ها\s*:",
    r"برچسب[\u200c\s]*ها\s*:",
]
JUNK_LINE_RE = re.compile("|".join(JUNK_LINE_PATTERNS), re.IGNORECASE)

# Agency dateline prefixes to emphasize cleanly at start of article without changing text
DATELINE_PREFIX_RE = re.compile(
    r"^((?:خبرگزاری هرانا|کانون حقوق بشر ایران|سازمان حقوق بشری هه[\u200c\s]?نگاو|رادیو فردا)[^–—\-]{0,55}[–—\-])\s*"
)


def clean_whitespace(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\xa0", " ").replace("\r", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def normalize_persian_key(text: str) -> str:
    """Normalize Persian text for deduplication (titles and tags)."""
    t = clean_whitespace(text).lower()
    t = t.replace("ي", "ی").replace("ك", "ک").replace("ۀ", "ه")
    t = t.replace("\u200c", "").replace("\u200f", "").replace("\u200e", "")
    t = re.sub(r"[^\w\u0600-\u06FF]+", "", t)
    return t


def clean_title(title: str, suffixes: Optional[List[str]] = None) -> str:
    t = clean_whitespace(title)
    if suffixes:
        for suf in suffixes:
            if t.endswith(suf):
                t = t[: -len(suf)].strip(" -–—|")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def extract_json_ld_objects(soup: BeautifulSoup) -> List[dict]:
    objs: List[dict] = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            parsed = json.loads(raw)
        except Exception:
            continue
        if isinstance(parsed, dict):
            if "@graph" in parsed and isinstance(parsed["@graph"], list):
                objs.extend([x for x in parsed["@graph"] if isinstance(x, dict)])
            else:
                objs.append(parsed)
        elif isinstance(parsed, list):
            objs.extend([x for x in parsed if isinstance(x, dict)])
    return objs


def find_meta(soup: BeautifulSoup, prop_or_name: str) -> str:
    tag = soup.find("meta", property=prop_or_name) or soup.find("meta", attrs={"name": prop_or_name})
    if tag and tag.get("content"):
        return clean_whitespace(tag["content"])
    return ""


# Substrings that must NEVER appear in post labels / related tags
BLOCKED_TAG_SUBSTRINGS = (
    "اطلاعات",
    "اداره اطلاعات",
)


def is_blocked_tag(tag: str) -> bool:
    norm = normalize_persian_key(tag)
    return any(normalize_persian_key(b) in norm for b in BLOCKED_TAG_SUBSTRINGS)


def clean_tags(raw_tags: Iterable[str], section_label: str, ignore_list: Optional[set] = None, max_tags: int = 5) -> List[str]:
    """Deduplicate and sanitize Persian tags while respecting Blogger label limits."""
    ignore = {normalize_persian_key(x) for x in (ignore_list or set())}
    ignore.add(normalize_persian_key(section_label))
    seen = set()
    cleaned: List[str] = []

    for raw in raw_tags:
        tag = clean_whitespace(raw).strip("،,؛;.#:\u200c ")
        if not tag or len(tag) < 2 or len(tag) > 45:
            continue
        if is_blocked_tag(tag):
            continue
        # Blogger forbids comma inside a single label
        tag = tag.replace(",", " ").replace("،", " ").strip()
        key = normalize_persian_key(tag)
        if not key or key in seen or key in ignore:
            continue
        seen.add(key)
        cleaned.append(tag)
        if len(cleaned) >= max_tags:
            break
    return cleaned


def _render_inline(node: Tag) -> str:
    """Recursively sanitize inline HTML inside a paragraph/heading/list item."""
    parts: List[str] = []
    for child in node.children:
        if isinstance(child, NavigableString):
            txt = str(child)
            if txt:
                parts.append(txt)
        elif isinstance(child, Tag):
            name = child.name.lower()
            if name in ("script", "style", "noscript", "iframe", "svg", "button", "input", "form"):
                continue
            if name == "br":
                parts.append("<br/>")
            elif name in ("strong", "b"):
                inner = _render_inline(child).strip()
                if inner:
                    parts.append(f"<strong>{inner}</strong>")
            elif name in ("em", "i"):
                inner = _render_inline(child).strip()
                if inner:
                    parts.append(f"<em>{inner}</em>")
            elif name == "a":
                # Keep link text cleanly without injecting external spam/broken links into paragraphs
                inner = _render_inline(child)
                if inner:
                    parts.append(inner)
            else:
                inner = _render_inline(child)
                if inner:
                    parts.append(inner)
    result = "".join(parts)
    result = re.sub(r"[ \t]+", " ", result)
    result = re.sub(r"\s*<br/>\s*(<br/>\s*)+", "<br/>", result)
    return result.strip()


def _is_junk_text(text: str) -> bool:
    t = clean_whitespace(text)
    if not t:
        return True
    if JUNK_LINE_RE.search(t):
        return True
    # Drop pure social link rows like "تلگرام / ایکس / اینستاگرام"
    if len(t) < 90 and sum(k in t for k in ("تلگرام", "اینستاگرام", "یوتیوب", "فیسبوک", "ایکس")) >= 2:
        return True
    return False


def sanitize_body_container(container: Tag, extra_remove_selectors: Optional[List[str]] = None) -> tuple[str, str]:
    """
    Convert a raw article DOM container into clean, semantic, Blogger-safe HTML
    and plain text while preserving headings, bold emphasis, blockquotes, and lists.
    """
    # Work on a fresh parsed copy so caller DOM isn't mutated unexpectedly
    clone = BeautifulSoup(str(container), "lxml")
    root = clone.body.next_element if clone.body else clone

    # Remove noise elements
    base_remove = [
        "script", "style", "noscript", "iframe", "form", "button", "svg",
        "nav", "aside", "footer", "audio", "video",
        ".sharedaddy", ".addtoany_share_save_container", ".jeg_post_tags",
        ".jeg_share_button", ".wsw__embed", ".related-posts", ".post-tags",
        ".social-share", ".newsletter", ".advertisement", ".ads",
    ]
    for sel in base_remove + (extra_remove_selectors or []):
        for el in root.select(sel):
            el.decompose()

    blocks: List[str] = []
    plain_parts: List[str] = []
    skip_next_list = False
    first_para_done = False

    def walk_blocks(parent: Tag) -> None:
        nonlocal skip_next_list, first_para_done
        for child in parent.children:
            if not isinstance(child, Tag):
                if isinstance(child, NavigableString):
                    txt = clean_whitespace(str(child))
                    if len(txt) > 35 and not _is_junk_text(txt):
                        blocks.append(f"<p>{txt}</p>")
                        plain_parts.append(txt)
                continue

            name = child.name.lower()
            classes = " ".join(child.get("class") or [])
            text = clean_whitespace(child.get_text(" ", strip=True))

            # Skip empty blocks or junk sections
            if not text:
                continue

            if _is_junk_text(text):
                # If this is a "Related news" heading, also skip the list immediately following it
                if name in ("h2", "h3", "h4"):
                    skip_next_list = True
                continue

            if name in ("ul", "ol") and skip_next_list:
                skip_next_list = False
                continue

            # IranHRS highlight lead h2 (has-background) -> styled lead paragraph
            if name in ("h2", "h3", "h4"):
                skip_next_list = False
                if "has-background" in classes or len(text) > 150:
                    blocks.append(f'<p class="news-lead"><strong>{text}</strong></p>')
                    plain_parts.append(text)
                else:
                    tag_name = "h2" if name == "h2" else "h3"
                    blocks.append(f"<{tag_name}>{text}</{tag_name}>")
                    plain_parts.append(text)
                continue

            if name == "p":
                skip_next_list = False
                inner = _render_inline(child)
                if not inner or _is_junk_text(BeautifulSoup(inner, "lxml").get_text(" ", strip=True)):
                    continue
                # Emphasize standard agency dateline prefix on first paragraph (without altering any word)
                if not first_para_done and "<strong>" not in inner[:40]:
                    m = DATELINE_PREFIX_RE.match(inner)
                    if m:
                        prefix = m.group(1)
                        rest = inner[m.end():]
                        inner = f"<strong>{prefix}</strong> {rest}"
                first_para_done = True
                blocks.append(f"<p>{inner}</p>")
                plain_parts.append(text)
                continue

            if name == "blockquote":
                skip_next_list = False
                inner = _render_inline(child)
                if inner:
                    blocks.append(f"<blockquote>{inner}</blockquote>")
                    plain_parts.append(text)
                continue

            if name in ("ul", "ol"):
                skip_next_list = False
                lis = []
                for li in child.find_all("li", recursive=False):
                    li_inner = _render_inline(li)
                    li_txt = clean_whitespace(li.get_text(" ", strip=True))
                    if li_inner and not _is_junk_text(li_txt):
                        lis.append(f"<li>{li_inner}</li>")
                        plain_parts.append(li_txt)
                if lis:
                    blocks.append(f"<{name}>" + "".join(lis) + f"</{name}>")
                continue

            if name in ("div", "section", "article"):
                # Skip figures/images blocks here (lead image is handled cleanly at top; avoids promo posters)
                if "wp-block-image" in classes or "figure" in classes:
                    continue
                # If div contains direct text without nested block children, treat as a paragraph (HRA pattern!)
                has_block_child = child.find(["p", "div", "h2", "h3", "h4", "ul", "ol", "blockquote", "section"]) is not None
                if not has_block_child:
                    inner = _render_inline(child)
                    if inner and len(text) >= 15 and not _is_junk_text(text):
                        if not first_para_done and "<strong>" not in inner[:40]:
                            m = DATELINE_PREFIX_RE.match(inner)
                            if m:
                                inner = f"<strong>{m.group(1)}</strong> {inner[m.end():]}"
                        first_para_done = True
                        blocks.append(f"<p>{inner}</p>")
                        plain_parts.append(text)
                else:
                    walk_blocks(child)
                continue

    walk_blocks(root)

    # Deduplicate consecutive identical paragraphs (sometimes CMS repeats lead)
    deduped_blocks: List[str] = []
    prev_norm = ""
    for blk in blocks:
        norm = normalize_persian_key(BeautifulSoup(blk, "lxml").get_text(" ", strip=True))
        if norm and norm == prev_norm:
            continue
        prev_norm = norm
        deduped_blocks.append(blk)

    clean_html = "\n".join(deduped_blocks)
    plain_text = "\n\n".join(plain_parts)
    return clean_html, plain_text
