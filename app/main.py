from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import settings
from app.services.ai import enrich_articles
from app.services.news import fetch_articles

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="AI News Aggregator", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class HealthResponse(BaseModel):
    status: str
    news_api: bool
    ai_api: bool
    ai_provider: str


class NewsResponse(BaseModel):
    topic: str
    digest: str
    articles: list[dict]
    count: int
    ai_fallback: bool = False


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        news_api=settings.news_configured,
        ai_api=settings.ai_configured,
        ai_provider=settings.ai_provider_normalized,
    )


@app.get("/api/news", response_model=NewsResponse)
async def get_news(
    topic: str = Query(..., min_length=1, max_length=200, description="News topic to search"),
) -> NewsResponse:
    topic = topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic cannot be empty.")

    if not settings.news_configured:
        raise HTTPException(
            status_code=503,
            detail="NewsAPI is not configured. Set NEWS_API_KEY in environment variables.",
        )

    if not settings.ai_configured:
        if settings.ai_provider_normalized == "gemini":
            detail = "Gemini API is not configured. Set GEMINI_API_KEY (free: https://aistudio.google.com/apikey)."
        else:
            detail = "Anthropic API is not configured. It requires paid credits, or switch to AI_PROVIDER=gemini."
        raise HTTPException(status_code=503, detail=detail)

    try:
        articles = await fetch_articles(topic)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch news: {exc}") from exc

    if not articles:
        return NewsResponse(topic=topic, digest="No recent articles found for this topic.", articles=[], count=0)

    try:
        digest, enriched, ai_fallback = await enrich_articles(topic, articles)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        detail = str(exc)
        if "key=" in detail or "apikey" in detail.lower():
            detail = "AI processing failed. Please try again in a minute."
        raise HTTPException(status_code=502, detail=detail) from exc

    return NewsResponse(
        topic=topic,
        digest=digest,
        articles=enriched,
        count=len(enriched),
        ai_fallback=ai_fallback,
    )


@app.get("/")
async def index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not found.")
    return FileResponse(index_path)


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=True)
