"""Writes fresh fake-listing ads with Google Gemini (free tier).

Needs GEMINI_API_KEY in .env. Without it, or on any problem, generate() returns None and the bot uses the
hand-written bank instead. The car, year and photo search come from stories.py, so the photos always match.
"""
import json
import logging
import os
import random
import re
import uuid

import requests

from .ads import Ad
from .stories import STORIES, Story

log = logging.getLogger(__name__)

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-2.5-flash"
TIMEOUT = 90
MIN_LINES, MAX_LINES = 6, 8
MAX_LINE_CHARS = 90
FORBIDDEN = re.compile(r"https?://|www\.|\.com|sahibinden|\b0\d{3}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b|\d{10,}", re.I)

PROMPT = """Türkçe, komik bir KURGU araba ilanı ve alıcı-satıcı mesajlaşması yaz.
Araba: {car}
Yıl: {year} veya daha eski bir yıl
Kurallar:
- Tamamen uydurma olsun. Gerçek kişi, gerçek telefon, adres, site adı veya gerçek ilan kullanma.
- Hiçbir gerçek ilan sitesine veya markaya atıfta bulunma.
- Espri arabanın klasik olmasından, eski teknolojisinden ve günlük sorunlarından gelsin. Hakaret, cinsellik, siyaset ve din yok.
- Mesajlar kısa olsun (en fazla {max_chars} karakter). {min_lines}-{max_lines} mesaj, alıcı ilk başlasın, sırayla konuşsun.
- Başlık en fazla 80 karakter olsun ve "Satılık" kelimesini içersin.
Yalnızca şu biçimde JSON döndür:
{{"headline": "...", "year": "...", "km": "...", "place": "...", "price": "...", "description": "...",
 "dialogue": [{{"who": "buyer", "text": "..."}}, {{"who": "seller", "text": "..."}}]}}
"""


def _clean(value, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def build_ad(data: dict, story: Story) -> Ad | None:
    """Validate the model output. Anything odd is rejected so the bot never uploads a broken or unsafe ad."""
    headline = _clean(data.get("headline"), 80)
    if not headline or "satılık" not in headline.lower():
        return None
    try:
        year = int(re.sub(r"\D", "", str(data.get("year", ""))) or 0)
    except ValueError:
        return None
    if not 1900 <= year <= (story.max_year or 2000):
        return None

    raw = data.get("dialogue") or []
    if not MIN_LINES <= len(raw) <= MAX_LINES:
        return None
    dialogue = []
    for i, line in enumerate(raw):
        who = str(line.get("who", "")).strip().lower()
        text = _clean(line.get("text"), MAX_LINE_CHARS + 1)
        expected = "buyer" if i % 2 == 0 else "seller"
        if who != expected or not 2 <= len(text) <= MAX_LINE_CHARS:
            return None
        dialogue.append((who, text))

    fields = [headline, _clean(data.get("km"), 30), _clean(data.get("place"), 30),
              _clean(data.get("price"), 40), _clean(data.get("description"), 160)]
    texts = fields + [t for _, t in dialogue]
    if any(FORBIDDEN.search(t) for t in texts):
        return None

    return Ad(
        id=f"gen-{uuid.uuid4().hex[:10]}",
        headline=headline,
        year=str(year),
        km=fields[1] or "Sayaç dostça",
        place=fields[2] or "Türkiye",
        price=fields[3] or "Pazarlık yok",
        description=fields[4] or "Hasar kaydı yok.",
        dialogue=tuple(dialogue),
        photo_queries=story.image_queries,
        must_contain=story.must_contain,
        max_year=story.max_year,
        exclude=story.exclude,
        hashtags=("#shorts", "#komik", "#satilik", "#klasikaraba"),
    )


def _call(key: str, model: str, prompt: str) -> dict:
    resp = requests.post(
        API.format(model=model),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
        },
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)


def generate() -> Ad | None:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    story = random.choice(STORIES)
    prompt = PROMPT.format(car=story.image_queries[0], year=story.max_year or "1980",
                           max_chars=MAX_LINE_CHARS, min_lines=MIN_LINES, max_lines=MAX_LINES)
    try:
        ad = build_ad(_call(key, model, prompt), story)
    except Exception as err:  # quota, network, bad JSON: the bank takes over
        log.warning("gemini ad failed: %s", err)
        return None
    if ad is None:
        log.warning("gemini ad rejected by validation (car: %s)", story.image_queries[0])
    return ad
