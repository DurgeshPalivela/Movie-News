#!/usr/bin/env python3
"""
TollyPulse Auto-Fetcher
Pulls Telugu / Tollywood movie news, new songs, trailers, OTT releases,
and box office updates from free public RSS feeds, clusters duplicates,
and saves daily editions under ./data/YYYY-MM-DD.json.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.request
from pathlib import Path
from typing import Dict, List, Set

import feedparser

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

FEEDS: Dict[str, List[tuple[str, str]]] = {
    "Movies": [
        ("Filmibeat Telugu", "https://www.filmibeat.com/rss/feeds/telugu-fb.xml"),
        ("123Telugu", "https://www.123telugu.com/feed/atom"),
        ("Telugu Bulletin", "https://www.telugubulletin.com/movies/feed"),
        ("Google News Tollywood", "https://news.google.com/rss/search?q=Tollywood+Telugu+movie+news&hl=en-IN&gl=IN&ceid=IN:en"),
    ],
    "Songs": [
        ("Telugu New Songs", "https://news.google.com/rss/search?q=Telugu+movie+new+song+lyrical+release&hl=en-IN&gl=IN&ceid=IN:en"),
        ("Tollywood Music Buzz", "https://news.google.com/rss/search?q=Tollywood+song+OR+soundtrack+OR+music+director&hl=en-IN&gl=IN&ceid=IN:en"),
    ],
    "Trailers": [
        ("Trailers & Teasers", "https://news.google.com/rss/search?q=Telugu+movie+trailer+OR+teaser+OR+%22first+look%22&hl=en-IN&gl=IN&ceid=IN:en"),
        ("Glimpse & Announcements", "https://news.google.com/rss/search?q=Tollywood+glimpse+OR+title+announcement+OR+release+date&hl=en-IN&gl=IN&ceid=IN:en"),
    ],
    "OTT": [
        ("Telugu OTT Updates", "https://news.google.com/rss/search?q=Telugu+OTT+release+Netflix+OR+Prime+OR+Aha+OR+Hotstar&hl=en-IN&gl=IN&ceid=IN:en"),
    ],
    "BoxOffice": [
        ("Track Tollywood", "https://www.tracktollywood.com/feed"),
        ("Box Office Buzz", "https://news.google.com/rss/search?q=Tollywood+box+office+collection&hl=en-IN&gl=IN&ceid=IN:en"),
    ],
}

TRENDS_FEEDS: List[tuple[str, str]] = [
    ("Tollywood Viral", "https://news.google.com/rss/search?q=Telugu+cinema+viral+trending&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Google Trends India", "https://trends.google.com/trending/rss?geo=IN"),
]

STOPWORDS: Set[str] = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "as", "is", "are", "was", "were", "be",
    "it", "this", "that", "after", "over", "new", "says", "say", "will",
    "how", "why", "what", "who", "more", "than", "into", "about", "out",
    "telugu", "movie", "film", "news",
}

MAX_STORIES_PER_CATEGORY = 6
MAX_TRENDS = 6


def strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    clean = html.unescape(clean)
    return re.sub(r"\s+", " ", clean).strip()


def truncate(text: str, limit: int = 210) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def tokenize(title: str) -> Set[str]:
    words = re.findall(r"[a-z0-9]{3,}", title.lower())
    return {w for w in words if w not in STOPWORDS}


def similarity(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def fetch_rss_bytes(url: str, timeout: int = 12) -> bytes | None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "TollyPulseBot/1.0 (+https://github.com/)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except Exception as exc:
        print(f"[WARN] Could not fetch {url}: {exc}")
        return None


def parse_entry_time(entry) -> dt.datetime:
    for attr in ("published_parsed", "updated_parsed"):
        parsed = getattr(entry, attr, None)
        if parsed:
            return dt.datetime(*parsed[:6], tzinfo=dt.timezone.utc)
    return dt.datetime.now(dt.timezone.utc)


def clean_google_news_title(title: str, default_source: str) -> tuple[str, str]:
    if " - " in title:
        parts = title.rsplit(" - ", 1)
        if len(parts[1]) <= 35:
            return parts[0].strip(), parts[1].strip()
    return title, default_source


def build_edition() -> None:
    now_utc = dt.datetime.now(dt.timezone.utc)
    today_str = now_utc.strftime("%Y-%m-%d")
    edition_path = DATA_DIR / f"{today_str}.json"

    collected_stories: List[dict] = []
    counts: Dict[str, int] = {k: 0 for k in FEEDS.keys()}

    for category, feed_list in FEEDS.items():
        cat_clusters: List[dict] = []
        for source_name, feed_url in feed_list:
            raw = fetch_rss_bytes(feed_url)
            if not raw:
                continue
            parsed = feedparser.parse(raw)
            for entry in parsed.entries[:12]:
                raw_title = strip_html(getattr(entry, "title", ""))
                link = getattr(entry, "link", "").strip()
                if not raw_title or not link:
                    continue

                title, actual_source = clean_google_news_title(raw_title, source_name)
                summary = strip_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))
                if not summary or summary.lower().startswith(title.lower()[:25]):
                    summary = f"Latest {category.lower()} update reported by {actual_source}. Open the link below for full details."
                summary = truncate(summary, 220)
                entry_dt = parse_entry_time(entry)

                tokens = tokenize(title)
                merged = False
                for existing in cat_clusters:
                    if similarity(tokens, existing["_tokens"]) >= 0.52:
                        existing["clusterCount"] += 1
                        if actual_source not in existing["sources"]:
                            existing["sources"].append(actual_source)
                        existing["sourceLinks"].append({"name": actual_source, "url": link})
                        existing["_tokens"] |= tokens
                        merged = True
                        break

                if not merged:
                    cat_clusters.append({
                        "id": f"tp-{today_str}-{len(collected_stories) + len(cat_clusters) + 1}",
                        "date": today_str,
                        "category": category,
                        "title": truncate(title, 125),
                        "summary": summary,
                        "why": f"Trending {category.lower()} update covered by {actual_source}.",
                        "utcTime": entry_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "readMin": 2,
                        "clusterCount": 1,
                        "url": link,
                        "sources": [actual_source],
                        "sourceLinks": [{"name": actual_source, "url": link}],
                        "_tokens": tokens,
                    })

        cat_clusters.sort(key=lambda s: (s["clusterCount"], s["utcTime"]), reverse=True)
        selected = cat_clusters[:MAX_STORIES_PER_CATEGORY]
        for item in selected:
            item.pop("_tokens", None)
            item["why"] = (
                f"Tracked across {item['clusterCount']} source(s) in {category} today. "
                "Tap the source link below for full coverage, video, or song links."
            )
        collected_stories.extend(selected)
        counts[category] = len(selected)

    if not collected_stories and edition_path.exists():
        print("[INFO] No new stories fetched; keeping existing edition.")
        return

    trends: List[dict] = []
    seen_topics: Set[str] = set()
    for platform_label, t_url in TRENDS_FEEDS:
        raw = fetch_rss_bytes(t_url)
        if not raw:
            continue
        parsed = feedparser.parse(raw)
        for entry in parsed.entries[:8]:
            raw_topic = strip_html(getattr(entry, "title", ""))
            topic, src = clean_google_news_title(raw_topic, platform_label)
            if not topic or topic.lower() in seen_topics:
                continue
            seen_topics.add(topic.lower())
            approx_traffic = strip_html(getattr(entry, "ht_approx_traffic", ""))
            link = getattr(entry, "link", "").strip()
            score = max(58, 98 - len(trends) * 6)
            why_text = (
                f"Trending search spike in India ({approx_traffic} searches)."
                if approx_traffic
                else f"Viral Tollywood buzz via {src}."
            )
            trends.append({
                "rank": len(trends) + 1,
                "topic": truncate(topic, 52),
                "platform": platform_label,
                "score": score,
                "why": why_text,
                "url": link,
            })
            if len(trends) >= MAX_TRENDS:
                break
        if len(trends) >= MAX_TRENDS:
            break

    total_s = max(1, len(collected_stories))
    p_movies = round(((counts["Movies"] + counts["BoxOffice"]) / total_s) * 100)
    p_songs = round(((counts["Songs"] + counts["Trailers"]) / total_s) * 100)
    p_ott = max(0, 100 - p_movies - p_songs)

    top_bullets = [s["title"] for s in collected_stories[:3]] or [
        "TollyPulse auto-update ran successfully; fresh Telugu movie & song updates will appear shortly."
    ]

    edition = {
        "date": today_str,
        "label": now_utc.strftime("%A, %b %d, %Y"),
        "short": now_utc.strftime("%b %d"),
        "updatedUtc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "headline": f"TollyPulse Daily — {now_utc.strftime('%b %d')}: Telugu movies, new songs, trailers & OTT updates.",
        "bullets": top_bullets,
        "sourceMix": [
            {"label": "Movies & Box Office", "pct": p_movies, "color": "bg-amber-500"},
            {"label": "Songs & Trailers", "pct": p_songs, "color": "bg-rose-500"},
            {"label": "OTT Releases", "pct": p_ott, "color": "bg-indigo-500"},
        ],
        "stories": collected_stories,
        "trends": trends,
    }

    edition_path.write_text(json.dumps(edition, indent=2, ensure_ascii=False), encoding="utf-8")

    all_dates = sorted(
        p.stem for p in DATA_DIR.glob("????-??-??.json")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem)
    )
    index_data = {
        "lastUpdatedUtc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "latestDate": all_dates[-1] if all_dates else today_str,
        "dates": all_dates,
    }
    (DATA_DIR / "index.json").write_text(json.dumps(index_data, indent=2), encoding="utf-8")
    print(f"[OK] Saved {edition_path.name} with {len(collected_stories)} Tollywood updates and {len(trends)} trends.")


if __name__ == "__main__":
    build_edition()
