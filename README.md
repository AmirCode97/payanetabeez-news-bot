# ربات خودکار خبررسانی وبلاگ «پایان تبعیض برای زنان» (Blogger + GitHub Actions)

این پروژه یک ربات کامل و حرفه‌ای برای جمع‌آوری خودکار اخبار از ۷ بخش خبری، بهینه‌سازی تصاویر، ساخت URL سئو (Permalink)، توضیحات متا (Search Description)، برچسب‌های مرتبط، ذکر منبع خبر، و انتشار خودکار هر **۶ ساعت یک‌بار** از طریق **GitHub Actions** روی وبلاگ Blogger (`https://payanetabeez.blogspot.com/`) است.

---

## منابع و دسته‌بندی‌های تنظیم‌شده

| بخش وبلاگ (برچسب اصلی) | منبع خبری | تعداد خبر جدید در هر اجرا |
|---|---|---|
| **حقوق بشر** | کانون حقوق بشر ایران (`iranhrs.org`) | ۲ خبر |
| **گزارش ویژه** | کانون حقوق بشر ایران (`iranhrs.org`) | ۱ خبر |
| **وضعیت زندانیان** | خبرگزاری هرانا (`hra-news.org`) | ۳ خبر |
| **اعدام** | خبرگزاری هرانا (`hra-news.org`) | ۲ خبر |
| **بازداشت** | سازمان حقوق بشری هه‌نگاو (`hengaw.org`) | ۳ خبر |
| **کارگران** | خبرگزاری هرانا (`hra-news.org`) | ۳ خبر |
| **بین‌الملل** | رادیو فردا (`radiofarda.com`) | ۳ خبر |

---

## ۱. تست کامل روی سرور لوکال (قبل از اتصال به وبلاگ اصلی)

```bash
pip install -r requirements.txt
python -m src.main --mode local
python local_server.py
```

سپس در مرورگر باز کنید: `http://127.0.0.1:8080`

در پیش‌نمایش لوکال می‌توانید:
- صفحه اصلی (تیتر فوری، هرو ۳ کارته، لیست اخبار، سایدبار)
- تک‌تک بخش‌های منو (`/search/label/...`)
- صفحه کامل هر خبر (تصویر HD بهینه‌شده، متن تمیز و Justified، تیترهای Bold، برچسب‌های مرتبط، منبع خبر، و بخش ۳ کارته **«مطالب دیگر»**)
- و کادر بررسی سئو (Permalink انگلیسی کوتاه، Search Description ~۱۵۰ کاراکتری، حجم و ابعاد تصویر بهینه‌شده) را ببینید.

---

## ۲. نصب قالب بهینه‌شده نسخه ۱۰ روی وبلاگ Blogger

فایل قالب بهینه‌شده در مسیر زیر آماده است:
`theme/payanetabeez-theme-v10.xml`

مراحل نصب:
1. وارد پنل مدیریت Blogger شوید -> **Theme (قالب)** -> فلش کنار Customize -> **Backup** بگیرید.
2. دوباره فلش کنار Customize -> **Edit HTML (ویرایش HTML)** را بزنید.
3. کل کد قبلی را پاک کرده و کل محتوای فایل `theme/payanetabeez-theme-v10.xml` را جایگزین و **Save** کنید.

---

## ۳. نحوه گرفتن Blogger API Refresh Token دائمی (بدون نیاز به رمز Gmail دوستتان!)

### الف) دسترسی بدون نیاز به جیمیل دوستتان
نیازی نیست وارد جیمیل دوستتان شوید!
1. دوستتان وارد پنل Blogger -> **Settings (تنظیمات)** -> بخش **Permissions (اجازه‌ها)** شود.
2. گزینه **Invite more authors (دعوت نویسندگان بیشتر)** را بزند و ایمیل **جیمیل خودتان** (یا یک جیمیل مخصوص ربات) را دعوت کند.
3. شما ایمیل دعوت را قبول کنید. از این لحظه جیمیل خودتان اجازه ارسال پست به وبلاگ با شناسه `5408196013254130594` را دارد.

### ب) ساخت Refresh Token **دائمی** (که هفتگی منقضی نشود!)
1. با همان جیمیل خودتان وارد [Google Cloud Console](https://console.cloud.google.com/) شوید و یک پروژه جدید بسازید (مثلاً `PayaneTabeez-Bot`).
2. از منوی **APIs & Services -> Library**، سرویس **Blogger API v3** را جستجو و **Enable** کنید.
3. وارد **APIs & Services -> OAuth consent screen** شوید:
   - نوع را **External** انتخاب کنید و نام اپلیکیشن و ایمیلتان را پر کنید.
   - **نکته طلایی برای دائمی شدن توکن:** در صفحه OAuth consent screen دکمه **Publish App (انتشار اپلیکیشن)** را بزنید تا وضعیت از `Testing` به **`In production`** تغییر کند!
   - *(اگر در حالت Testing بماند، گوگل هر ۷ روز یک‌بار Refresh Token را باطل می‌کند؛ اما در حالت `In production` توکن **دائمی** است و مادامی که ربات هر ۶ ساعت اجرا شود هرگز منقضی نمی‌شود!)*
4. وارد **APIs & Services -> Credentials** -> **+ Create Credentials** -> **OAuth client ID** شوید:
   - Application type: **Desktop app**
   - فایل JSON را دانلود کرده و با نام `client_secret.json` در پوشه اصلی پروژه بگذارید.
5. این دستور را یک بار اجرا کنید:
   ```bash
   python scripts/get_refresh_token.py
   ```
   - اگر صفحه گوگل هشدار داد *"Google hasn't verified this app"*، روی **Advanced** و سپس **Go to ... (unsafe)** کلیک کنید و اجازه دسترسی بدهید (چون اپلیکیشن شخصی خودتان است کاملاً امن است).
   - اسکریپت ۴ مقدار زیر را به شما نمایش می‌دهد و اتصال به وبلاگ را هم تست می‌کند:
     - `BLOGGER_BLOG_ID`
     - `BLOGGER_CLIENT_ID`
     - `BLOGGER_CLIENT_SECRET`
     - `BLOGGER_REFRESH_TOKEN`

---

## ۴. اتصال به GitHub Actions (اجرای خودکار هر ۶ ساعت)

1. یک ریپازیتوری (مثلاً Public یا ترجیحاً **Public** اگر از حالت `IMAGE_HOST_MODE=github` برای میزبانی رایگان و پرسرعت تصاویر استفاده می‌کنید!) در GitHub بسازید و کدها را Push کنید.
   *(توجه: فایل `.env` و `client_secret.json` در `.gitignore` هستند و هرگز به GitHub ارسال نمی‌شوند!)*
2. در ریپازیتوری GitHub وارد مسیر زیر شوید:
   **Settings -> Secrets and variables -> Actions -> New repository secret**
3. این ۴ Secret را اضافه کنید:
   - `BLOGGER_BLOG_ID` -> `5408196013254130594`
   - `BLOGGER_CLIENT_ID`
   - `BLOGGER_CLIENT_SECRET`
   - `BLOGGER_REFRESH_TOKEN`
4. وارد تب **Actions** شوید و برای اولین تست، ورک‌فلو `Automated Blogger News Bot (Every 6 Hours)` را انتخاب و روی **Run workflow** کلیک کنید. پس از آن، ربات خودکار هر **۶ ساعت** (`00:00`, `06:00`, `12:00`, `18:00` UTC) اجرا می‌شود.
