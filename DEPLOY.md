# Deploy to Railway

## Before you deploy

**NewsAPI free plan works only on `localhost`.** On Railway (public URL) NewsAPI returns an error unless you upgrade to a paid NewsAPI plan.

Options:
- Upgrade NewsAPI: https://newsapi.org/pricing
- Or test/deploy only the UI + Gemini (news fetch will fail until NewsAPI is upgraded)

**Gemini** free tier works on Railway but has daily rate limits (preview mode handles this).

---

## Step 1 — Push code to GitHub

```powershell
cd C:\Users\roma2\ai-news-dashboard
git init
git add .
git commit -m "AI News Aggregator — ready for Railway"
```

Create a new repo on https://github.com/new (empty, no README), then:

```powershell
git remote add origin https://github.com/YOUR_USERNAME/ai-news-dashboard.git
git branch -M main
git push -u origin main
```

---

## Step 2 — Create Railway project

1. Go to https://railway.app/
2. **New Project** → **Deploy from GitHub repo**
3. Select `ai-news-dashboard`
4. Railway detects Python via `requirements.txt` / `nixpacks.toml`

---

## Step 3 — Environment variables

In Railway → your service → **Variables**, add:

| Variable | Value |
|----------|--------|
| `NEWS_API_KEY` | your NewsAPI key |
| `AI_PROVIDER` | `gemini` |
| `GEMINI_API_KEY` | your Google AI Studio key |
| `MAX_ARTICLES` | `3` |

Do **not** upload `.env` — set variables in Railway UI only.

---

## Step 4 — Public URL

1. Service → **Settings** → **Networking**
2. **Generate Domain** (e.g. `ai-news-dashboard-production.up.railway.app`)
3. Open the URL — app should load

Health check: `https://YOUR-DOMAIN.up.railway.app/api/health`

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Build fails | Check Deploy Logs; Python 3.12 is set in `nixpacks.toml` |
| NewsAPI error on production | Free plan blocked — upgrade NewsAPI or use localhost |
| Gemini preview mode | Rate limit — normal on free tier |
| App crashes on start | Verify all Variables are set in Railway |
