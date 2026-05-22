from __future__ import annotations

import httpx

from app.config import settings

NEWS_API_URL = "https://newsapi.org/v2/everything"


async def fetch_articles(topic: str, limit: int | None = None) -> list[dict]:
    if not settings.news_configured:
        raise ValueError("NEWS_API_KEY is not configured. Add it to your .env file.")

    count = min(limit or settings.max_articles, 20)
    params = {
        "q": topic,
        "sortBy": "publishedAt",
        "language": "en",
        "pageSize": count,
        "apiKey": settings.news_api_key,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(NEWS_API_URL, params=params)
        response.raise_for_status()
        data = response.json()

    if data.get("status") != "ok":
        message = data.get("message", "NewsAPI request failed")
        raise ValueError(message)

    articles: list[dict] = []
    for item in data.get("articles", []):
        if not item.get("title") or item.get("title") == "[Removed]":
            continue
        articles.append(
            {
                "title": item.get("title", ""),
                "source": (item.get("source") or {}).get("name", "Unknown"),
                "description": item.get("description") or "",
                "url": item.get("url") or "",
                "published_at": item.get("publishedAt") or "",
                "image": item.get("urlToImage") or "",
            }
        )

    return articles[:count]
