import re
from typing import List
from src.models import ScrapedArticle
from src.scrapers.sanitizer import clean_whitespace, is_blocked_tag, normalize_persian_key

# English stopwords stripped when compacting source slugs
EN_STOPWORDS = {
    "the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or",
    "with", "from", "by", "as", "about", "into", "over", "after", "under",
    "is", "are", "was", "were", "be", "been", "has", "have", "had", "that",
    "this", "his", "her", "their", "its", "their", "regarding", "during",
}

# Curated Persian -> English SEO keyword dictionary for clean short Blogger permalinks
FA_SEO_DICT = {
    "حقوق بشر": "human-rights",
    "زندانی سیاسی": "political-prisoner",
    "زندانیان سیاسی": "political-prisoners",
    "زندانیان": "prisoners",
    "زندانی": "prisoner",
    "زندان اوین": "evin-prison",
    "زندان قزلحصار": "qezelhesar-prison",
    "زندان تهران بزرگ": "tehran-prison",
    "زندان": "prison",
    "سلول انفرادی": "solitary",
    "حکم اعدام": "death-sentence",
    "اعدام": "execution",
    "بازداشت": "detention",
    "دستگیری": "arrest",
    "آزادی": "release",
    "وثیقه": "bail",
    "اعتصاب غذا": "hunger-strike",
    "اعتصاب": "strike",
    "اعتراضات": "protests",
    "اعتراض": "protest",
    "تجمع": "rally",
    "کارگران": "workers",
    "کارگر": "worker",
    "معلمان": "teachers",
    "فرهنگیان": "teachers",
    "دانشجویان": "students",
    "دانشجو": "student",
    "زنان": "women",
    "زن": "woman",
    "کودکان": "children",
    "کودک": "child",
    "وکیل": "lawyer",
    "وکلا": "lawyers",
    "دادگاه": "court",
    "حبس": "imprisonment",
    "تبعید": "exile",
    "انتقال": "transfer",
    "احضار": "summons",
    "شکنجه": "torture",
    "نقض": "violation",
    "گزارش ویژه": "special-report",
    "گزارش": "report",
    "قطعنامه": "resolution",
    "سازمان ملل": "un",
    "ایران": "iran",
    "تهران": "tehran",
    "کرج": "karaj",
    "مشهد": "mashhad",
    "اصفهان": "isfahan",
    "شیراز": "shiraz",
    "تبریز": "tabriz",
    "اهواز": "ahvaz",
    "زاهدان": "zahedan",
    "مهاباد": "mahabad",
    "سنندج": "sanandaj",
    "ایلام": "ilam",
    "کرمانشاه": "kermanshah",
    "ارومیه": "urmia",
    "رشت": "rasht",
    "یزد": "yazd",
    "کرمان": "kerman",
    "بوکان": "bukan",
    "دهلران": "dehloran",
    "کوردستان": "kurdistan",
    "کردستان": "kurdistan",
    "بلوچستان": "baluchestan",
    "خوزستان": "khuzestan",
    "آذربایجان": "azerbaijan",
    "بهائی": "bahai",
    "بهایی": "bahai",
    "روزنامه‌نگار": "journalist",
    "فعال مدنی": "civil-activist",
    "فعال کارگری": "labor-activist",
    "حوادث کار": "workplace-accident",
    "معوقات مزدی": "unpaid-wages",
    "حق دفاع": "right-to-defense",
    "بیمه": "insurance",
    "پلمب": "sealed",
    "جنگ": "war",
    "تحریم": "sanctions",
    "آمریکا": "us",
    "اروپا": "europe",
    "اسرائیل": "israel",
    "عراق": "iraq",
    "نفت": "oil",
    "انرژی": "energy",
    "اقتصاد": "economy",
    "مجلس": "parliament",
}

# Fallback Persian -> Latin transliteration map (for proper nouns if needed)
FA_TRANSLIT = {
    "ا": "a", "آ": "a", "ب": "b", "پ": "p", "ت": "t", "ث": "s",
    "ج": "j", "چ": "ch", "ح": "h", "خ": "kh", "د": "d", "ذ": "z",
    "ر": "r", "ز": "z", "ژ": "zh", "س": "s", "ش": "sh", "ص": "s",
    "ض": "z", "ط": "t", "ظ": "z", "ع": "a", "غ": "gh", "ف": "f",
    "ق": "gh", "ک": "k", "ك": "k", "گ": "g", "ل": "l", "م": "m",
    "ن": "n", "و": "o", "ه": "h", "ۀ": "h", "ی": "i", "ي": "i",
    "ئ": "i", "ة": "h",
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
}

DATELINE_STRIP_RE = re.compile(
    r"^(?:خبرگزاری هرانا|کانون حقوق بشر ایران|سازمان حقوق بشری هه[\u200c\s]?نگاو|رادیو فردا)[^–—\-]{0,55}[–—\-]\s*"
)


def generate_search_description(article: ScrapedArticle, max_len: int = 152) -> str:
    """
    Generate a clean ~150-character Persian SEO search description from the
    most important opening sentences of the news article.
    """
    raw_paras = [clean_whitespace(p) for p in article.plain_text.split("\n\n") if clean_whitespace(p)]
    if not raw_paras:
        return article.title[:max_len]

    # Clean leading agency datelines from each paragraph
    cleaned_paras = []
    for p in raw_paras[:3]:
        p_clean = DATELINE_STRIP_RE.sub("", p).strip()
        cleaned_paras.append(p_clean or p)

    # If the opening lead paragraph is already a crisp complete summary (75..max_len chars), use it cleanly
    if 75 <= len(cleaned_paras[0]) <= max_len:
        return cleaned_paras[0]

    # Join paragraphs with proper sentence punctuation if missing
    joined_parts = []
    for p in cleaned_paras:
        if p and p[-1] not in ".؟!…":
            joined_parts.append(p + ".")
        else:
            joined_parts.append(p)
    candidate = re.sub(r"\s+", " ", " ".join(joined_parts)).strip()

    if len(candidate) <= max_len:
        return candidate

    cut = candidate[: max_len - 1]
    last_space = cut.rfind(" ")
    if last_space > 100:
        cut = cut[:last_space]
    cut = cut.rstrip("،؛:.!؟-–— ")
    return f"{cut}…"


def _transliterate_word(word: str) -> str:
    out = []
    for ch in word:
        if ch in FA_TRANSLIT:
            out.append(FA_TRANSLIT[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch.lower())
    s = "".join(out)
    s = re.sub(r"(.)\1{2,}", r"\1", s)
    return s


def generate_seo_permalink(article: ScrapedArticle, slug_prefix: str = "iran") -> str:
    """
    Create a concise, 4-6 keyword English SEO permalink slug for Blogger.
    Uses clean English source slug if available; otherwise extracts whole-word
    domain keywords from the Persian title without substring false matches.
    """
    tokens: List[str] = []

    if article.source_slug:
        raw_parts = re.split(r"[-_]+", article.source_slug.lower())
        for p in raw_parts:
            p = re.sub(r"[^a-z0-9]", "", p)
            if not p or len(p) < 2 or p in EN_STOPWORDS:
                continue
            if p not in tokens:
                tokens.append(p)
            if len(tokens) >= 6:
                break

    if len(tokens) < 3:
        title_norm = article.title.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
        remaining = title_norm
        # Match longer multi-word dictionary terms first with strict Persian word boundaries
        for fa_term, en_term in sorted(FA_SEO_DICT.items(), key=lambda kv: -len(kv[0])):
            fa_norm = fa_term.replace("\u200c", " ")
            pattern = r"(?<![\u0600-\u06FF])" + re.escape(fa_norm) + r"(?![\u0600-\u06FF])"
            if re.search(pattern, remaining):
                remaining = re.sub(pattern, " ", remaining)
                for sub in en_term.split("-"):
                    if sub and sub not in tokens:
                        tokens.append(sub)
                if len(tokens) >= 5:
                    break

        # Ensure category prefix is included if still short
        for sub in slug_prefix.split("-"):
            if sub and sub not in tokens and len(tokens) < 5:
                tokens.append(sub)

        # Add 1-2 distinctive transliterated proper-noun words from unmatched title parts
        if len(tokens) < 5:
            fa_stopwords = {
                "است", "شدند", "کردند", "برای", "درباره", "توسط", "همچنان", "اعلام",
                "ادامه", "شهروند", "گزارشی", "مجموع", "جهت", "اجرای", "حکم", "دی",
                "ماه", "تداوم", "همزمان", "دیگر", "بخش", "نخست", "اصول", "اساسی",
                "حوزه", "ملی", "روز", "سال", "استان", "شهر", "دو", "سه", "چهار", "پنج", "شش",
            }
            words = re.findall(r"[\u0600-\u06FF]{3,}", remaining)
            for w in words:
                if w in fa_stopwords:
                    continue
                tr = _transliterate_word(w)
                if 3 <= len(tr) <= 12 and tr not in tokens:
                    tokens.append(tr)
                if len(tokens) >= 5:
                    break

    if not tokens:
        tokens = [slug_prefix or "iran-news", "report"]

    slug = "-".join(tokens[:6])
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    if len(slug) > 55:
        slug = slug[:55].rsplit("-", 1)[0]
    return slug


def build_blogger_labels(article: ScrapedArticle) -> List[str]:
    """
    Build Blogger post labels:
    - Primary section label ALWAYS first (matches top menu & category badge)
    - Followed by up to 4-5 clean related tags from the article
    - Strictly keeps total combined length <= 190 chars (Blogger API limit is 200)
    """
    labels: List[str] = [article.section_label]
    total_len = len(article.section_label)
    seen = {normalize_persian_key(article.section_label)}

    # Add article-scraped tags
    candidates = list(article.tags)

    # Helpful contextual fallback tags if source had fewer than 2 tags
    title_and_text = f"{article.title} {article.plain_text[:400]}"
    auto_topic_tags = [
        ("حقوق بشر", ["حقوق بشر", "نقض حقوق بشر"]),
        ("زندانی سیاسی", ["زندانی سیاسی", "زندانیان سیاسی", "زندان اوین"]),
        ("حقوق زنان", ["زنان", "دختران", "حجاب اجباری", "تبعیض"]),
        ("اعتراضات", ["اعتراضات", "تجمع اعتراضی", "اعتصاب"]),
        ("بازداشت", ["بازداشت", "دستگیر"]),
        ("اعدام", ["اعدام", "قصاص"]),
    ]
    if len(candidates) < 2:
        for tag_name, triggers in auto_topic_tags:
            if any(tr in title_and_text for tr in triggers):
                candidates.append(tag_name)

    for tag in candidates:
        clean = clean_whitespace(tag).replace(",", " ").replace("،", " ").strip(" .#\u200c")
        key = normalize_persian_key(clean)
        if not clean or not key or key in seen or is_blocked_tag(clean):
            continue
        if len(labels) >= 6:
            break
        if total_len + len(clean) + 2 > 188:
            continue
        seen.add(key)
        labels.append(clean)
        total_len += len(clean) + 2

    return labels
