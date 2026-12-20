# Dayline — Free Auto-Updating Daily News & Trends Launch Kit

Everything you need to launch **Dayline** live for **$0/month** using **GitHub + GitHub Actions + GitHub Pages**.

## Files Inside
- `index.html` — Live frontend reading `./data/index.json` and `./data/YYYY-MM-DD.json`
- `scripts/fetch_news.py` — Automated RSS fetcher + duplicate headline clustering + UTC date bucketing
- `.github/workflows/update_news.yml` — Runs automatically every 4 hours and commits new daily JSON files
- `requirements.txt` — Python dependency (`feedparser`)
- `data/` — Pre-seeded starter archive so the site opens cleanly on deploy

## 10-Minute Launch Steps (Zero Cost)

1. **Create a GitHub account** (if you don't have one) and click **New repository** → name it `dayline` → keep it **Public** → click **Create repository**.
2. **Upload all files from this folder** (including the hidden `.github` folder!).
   - Tip: If using the GitHub web uploader, drag-and-drop works best for files, or push via Git in a terminal:
     ```bash
     git init
     git add .
     git commit -m "Initial Dayline launch"
     git branch -M main
     git remote add origin https://github.com/<YOUR-USERNAME>/dayline.git
     git push -u origin main
     ```
3. **Allow GitHub Actions to commit updates:**
   - Go to **Settings → Actions → General → Workflow permissions**
   - Select **Read and write permissions** → click **Save**.
4. **Run your first live sync right now:**
   - Go to **Actions → Update Daily News Archive → Run workflow**.
   - Wait ~30 seconds until the green checkmark appears. Your repo now has a fresh live `data/YYYY-MM-DD.json`!
5. **Turn on your live website URL (GitHub Pages):**
   - Go to **Settings → Pages**
   - Under **Source**, choose **Deploy from a branch** → select `main` and `/ (root)` → click **Save**.
   - In ~1–2 minutes your live website is online at:
     `https://<YOUR-USERNAME>.github.io/dayline/`

## Optional Next Upgrades
- **Custom Domain:** Point any domain (e.g., `.com` or `.in`) to GitHub Pages or import the repo into Vercel/Netlify for faster global CDN.
- **AI 2-Minute Briefings:** Add a `GEMINI_API_KEY` inside **Settings → Secrets and variables → Actions** and call it in `fetch_news.py` to rewrite the 3-bullet daily briefing in natural language.
- **More Regional Feeds:** Edit the `FEEDS` dictionary in `scripts/fetch_news.py` to add Indian/local newspapers (e.g., The Hindu, Indian Express, NDTV) or specific niche topics.
