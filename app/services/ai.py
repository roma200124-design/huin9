from __future__ import annotations

import asyncio
import json
import re

import httpx

from app.config import settings

ANTHROPIC_MODEL = "claude-sonnet-4-20250514"
GEMINI_MODEL = "gemini-2.0-flash-lite"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

MAX_RETRIES = 3
RETRY_DELAYS = (3, 8, 15)
BATCH_SIZE = 2
BATCH_PAUSE_SEC = 5

POSITIVE_WORDS = {"growth", "gain", "rise", "success", "breakthrough", "win", "record", "boost", "profit", "up"}
NEGATIVE_WORDS = {"crash", "fall", "loss", "crisis", "war", "decline", "fail", "risk", "drop", "down", "hack", "fraud"}


def _build_prompt(topic: str, articles: list[dict], include_digest: bool = True) -> str:
    lines = []
    for i, article in enumerate(articles):
        desc = (article.get("description") or "")[:180]
        lines.append(
            f"[{i}] Title: {article['title']}\n"
            f"    Source: {article['source']}\n"
            f"    Description: {desc or 'N/A'}"
        )

    articles_block = "\n\n".join(lines)
    digest_field = (
        '"digest": "One short paragraph (3-4 sentences) summarizing these articles for this topic.",'
        if include_digest
        else ""
    )

    return f"""You are a news analyst. Topic: "{topic}".

Analyze exactly {len(articles)} articles. Respond with ONLY valid JSON (no markdown):

{{
  {digest_field}
  "articles": [
    {{"index": 0, "summary": "Exactly 2 sentences.", "sentiment": "positive|negative|neutral"}}
  ]
}}

Rules:
- One entry per index 0..{len(articles) - 1}.
- Each summary: exactly 2 sentences.
- Sentiment: positive, negative, or neutral.

Articles:

{articles_block}"""


def _parse_json_response(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _simple_sentiment(text: str) -> str:
    words = set(re.findall(r"[a-z]+", text.lower()))
    pos = len(words & POSITIVE_WORDS)
    neg = len(words & NEGATIVE_WORDS)
    if pos > neg:
        return "positive"
    if neg > pos:
        return "negative"
    return "neutral"


def _fallback_summary(article: dict) -> str:
    desc = (article.get("description") or "").strip()
    if desc:
        parts = re.split(r"(?<=[.!?])\s+", desc)
        summary = " ".join(parts[:2]).strip()
        if summary:
            return summary
    return f"{article['title']}. Full story at source link."


def _fallback_enrich(topic: str, articles: list[dict]) -> tuple[str, list[dict], bool]:
    digest = (
        f"AI summaries are temporarily unavailable (Gemini free tier limit). "
        f"Showing {len(articles)} headlines for «{topic}» with basic previews — try again in a few minutes for full AI analysis."
    )
    enriched = []
    for article in articles:
        text = f"{article.get('title', '')} {article.get('description', '')}"
        enriched.append(
            {
                **article,
                "summary": _fallback_summary(article),
                "sentiment": _simple_sentiment(text),
            }
        )
    return digest, enriched, True


def _apply_ai_results(
    articles: list[dict], parsed: dict, index_offset: int = 0
) -> tuple[str | None, list[dict]]:
    digest = parsed.get("digest")
    ai_articles = {item["index"]: item for item in parsed.get("articles", [])}

    enriched: list[dict] = []
    for i, article in enumerate(articles):
        ai_data = ai_articles.get(i, ai_articles.get(i + index_offset, {}))
        sentiment = ai_data.get("sentiment", "neutral")
        if sentiment not in ("positive", "negative", "neutral"):
            sentiment = "neutral"
        enriched.append(
            {
                **article,
                "summary": ai_data.get("summary", _fallback_summary(article)),
                "sentiment": sentiment,
            }
        )
    return digest, enriched


async def _call_gemini(prompt: str) -> str:
    if not settings.gemini_configured:
        raise ValueError(
            "GEMINI_API_KEY is not configured. Get a free key at https://aistudio.google.com/apikey"
        )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1536},
    }

    last_error: Exception | None = None

    async with httpx.AsyncClient(timeout=60.0) as client:
        for attempt in range(MAX_RETRIES):
            try:
                response = await client.post(
                    GEMINI_URL,
                    params={"key": settings.gemini_api_key},
                    json=payload,
                )

                if response.status_code == 429:
                    if attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(RETRY_DELAYS[attempt])
                        continue
                    raise ValueError("rate_limit")

                response.raise_for_status()
                data = response.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]

            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 429:
                    last_error = ValueError("rate_limit")
                    if attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(RETRY_DELAYS[attempt])
                        continue
                else:
                    last_error = ValueError(f"gemini_error_{exc.response.status_code}")
                if attempt >= MAX_RETRIES - 1:
                    raise last_error from exc
            except (KeyError, IndexError) as exc:
                raise ValueError("bad_response") from exc

    raise last_error or ValueError("rate_limit")


async def _call_anthropic(prompt: str) -> str:
    if not settings.anthropic_configured:
        raise ValueError("ANTHROPIC_API_KEY is not configured.")

    import anthropic

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    def _request() -> str:
        message = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text

    return await asyncio.to_thread(_request)


async def _enrich_with_gemini(topic: str, articles: list[dict]) -> tuple[str, list[dict], bool]:
    """Process in small batches to stay within free-tier limits."""
    all_enriched: list[dict] = []
    digest_parts: list[str] = []
    use_fallback = False

    for batch_start in range(0, len(articles), BATCH_SIZE):
        if batch_start > 0:
            await asyncio.sleep(BATCH_PAUSE_SEC)

        batch = articles[batch_start : batch_start + BATCH_SIZE]
        include_digest = batch_start == 0
        prompt = _build_prompt(topic, batch, include_digest=include_digest)

        try:
            raw = await _call_gemini(prompt)
            parsed = _parse_json_response(raw)
            digest, enriched = _apply_ai_results(batch, parsed)
            if digest:
                digest_parts.append(digest)
            all_enriched.extend(enriched)
        except ValueError as exc:
            if str(exc) == "rate_limit":
                use_fallback = True
                break
            raise

    if use_fallback or len(all_enriched) < len(articles):
        missing = articles[len(all_enriched) :]
        fb_digest, fb_enriched, _ = _fallback_enrich(topic, missing if missing else articles)
        if not all_enriched:
            return fb_digest, fb_enriched, True
        digest = digest_parts[0] if digest_parts else fb_digest
        digest += " (Partial AI — some cards use preview mode due to rate limit.)"
        _, fb_missing, _ = _fallback_enrich(topic, missing)
        return digest, all_enriched + fb_missing, True

    digest = digest_parts[0] if digest_parts else f"Latest news overview for «{topic}»."
    return digest, all_enriched, False


async def enrich_articles(topic: str, articles: list[dict]) -> tuple[str, list[dict], bool]:
    """Returns (digest, enriched_articles, used_fallback)."""
    if not settings.ai_configured:
        raise ValueError(
            "GEMINI_API_KEY is not configured. Get a free key at https://aistudio.google.com/apikey"
        )

    if not articles:
        return "No articles found for this topic.", [], False

    if settings.ai_provider_normalized == "anthropic":
        prompt = _build_prompt(topic, articles)
        raw = await _call_anthropic(prompt)
        parsed = _parse_json_response(raw)
        digest, enriched = _apply_ai_results(articles, parsed)
        return digest or f"News for «{topic}».", enriched, False

    try:
        return await _enrich_with_gemini(topic, articles)
    except ValueError:
        return _fallback_enrich(topic, articles)
