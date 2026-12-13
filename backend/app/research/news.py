"""Headlines from Yahoo Finance (via yfinance) plus an OPTIONAL lexicon sentiment tag.

The sentiment tag is a simple word-count heuristic. It is labelled as model output everywhere it is
shown and is never presented as a fact about the news.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

log = logging.getLogger(__name__)
SOURCE = "Yahoo Finance news (via yfinance)"

POS = set("""beat beats beating surge surges soared soar jump jumps jumped rally rallies rallied gain gains gained record
upgrade upgraded upgrades outperform strong stronger growth grow grows profit profits profitable rise rises rose rising
boost boosted bullish optimism optimistic expands expansion raises raised higher top tops exceeds exceeded win wins""".split())
NEG = set("""miss misses missed plunge plunges plunged fall falls fell drop drops dropped slump slumps tumble tumbles
tumbled downgrade downgraded downgrades underperform weak weaker loss losses decline declines declined cut cuts lawsuit
probe investigation bearish fear fears recession layoffs layoff warns warning lower lowers crash crashes slides slid
risk risks default bankruptcy fraud fine fined""".split())

TOPICS = {
    "earnings": r"\b(earnings|results|quarter|q[1-4]|revenue|eps|guidance)\b",
    "central_bank": r"\b(fed|fomc|federal reserve|powell|ecb|lagarde|bank of england|boe|rbi|boj|rate cut|rate hike|interest rate)\b",
    "inflation": r"\b(inflation|cpi|pce|prices index)\b",
    "employment": r"\b(jobs|payrolls|unemployment|jobless|labor market|labour market)\b",
}


def sentiment(text: str) -> dict:
    words = re.findall(r"[a-z]+", text.lower())
    p = sum(w in POS for w in words)
    n = sum(w in NEG for w in words)
    score = 0.0 if p + n == 0 else (p - n) / (p + n)
    label = "positive" if score > 0.2 else "negative" if score < -0.2 else "neutral"
    return {"label": label, "score": round(score, 2), "method": "lexicon heuristic (model output, not verified)"}


def normalise(item: dict) -> dict | None:
    c = item.get("content") if isinstance(item.get("content"), dict) else item
    title = c.get("title")
    if not title:
        return None
    link = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or c.get("link")
    pub = (c.get("provider") or {}).get("displayName") or c.get("publisher")
    ts = c.get("pubDate") or c.get("displayTime")
    if ts is None and item.get("providerPublishTime"):
        ts = datetime.fromtimestamp(item["providerPublishTime"], tz=timezone.utc).isoformat()
    summary = c.get("summary") or c.get("description") or ""
    text = f"{title}. {summary}"
    topics = [k for k, rx in TOPICS.items() if re.search(rx, text, re.I)]
    related = item.get("relatedTickers") or []
    return {"id": item.get("id") or c.get("id") or link, "title": title, "publisher": pub, "link": link,
            "time": ts, "summary": summary[:400], "topics": topics, "related": related,
            "sentiment": sentiment(text)}


def fetch(symbol: str, count: int = 20) -> list[dict]:
    import yfinance as yf
    try:
        raw = yf.Ticker(symbol).get_news(count=count)
    except TypeError:
        raw = yf.Ticker(symbol).news
    out = []
    for it in raw or []:
        n = normalise(it)
        if n:
            n["query_symbol"] = symbol
            out.append(n)
    return out
