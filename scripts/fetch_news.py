#!/usr/bin/env python3
"""
Dayline Auto-Fetcher
Pulls free RSS news & trend feeds, clusters duplicate headlines,
and writes date-indexed JSON editions under ./data/YYYY-MM-DD.json.
No paid API keys required.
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

# Free, public RSS feeds organized by category
FEEDS: Dict[str, List[tuple[str, str]]] = {
    "World": [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("The Guardian", "https://www.theguardian.com/world/rss"),
        ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ],
    "Tech": [
        ("The Verge", "https://www.theverge.com/rss/index.xml"),
        ("TechCrunch", "https://techcrunch.com/feed/"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
    ],
    "Business": [
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ("CNBC Top News", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
    ],
    "Sports": [
        ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
        ("ESPN Top Headlines", "https://www.espn.com/espn/rss/news"),
    ],
    "Social": [
        ("Reddit World News", "https://www.reddit.com/r/worldnews/top/.rss?t=day"),
        ("Reddit Technology", "https://www.reddit.com/r/technology/top/.rss?t=day"),
    ],
}

TRENDS_FEEDS: List[tuple[str, str]] = [
    ("Google Trends", "https://trends.google.com/trending/rss?geo=IN"),
    ("Google Trends Global", "https://trends.google.com/trending/rss?geo=US"),
]

STOPWORDS: Set[str] = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "as", "is", "are", "was", "were", "be",
    "it", "this", "that", "after", "over", "new", "says", "say", "will",
    "how", "why", "what", "who", "more", "than", "into", "about", "up",
}

MAX_STORIES_PER_CATEGORY = 5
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
        headers={"User-Agent": "DaylineNewsBot/1.0 (+https://github.com/)"},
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


def load_existing_edition(path: Path) -> dict | None:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def build_edition() -> None:
    now_utc = dt.datetime.now(dt.timezone.utc)
    today_str = now_utc.strftime("%Y-%m-%d")
    edition_path = DATA_DIR / f"{today_str}.json"

    collected_stories: List[dict] = []
    source_counts: Dict[str, int] = {"World": 0, "Tech": 0, "Business": 0, "Sports": 0, "Social": 0}

    for category, feed_list in FEEDS.items():
        cat_clusters: List[dict] = []
        for source_name, feed_url in feed_list:
            raw = fetch_rss_bytes(feed_url)
            if not raw:
                continue
            parsed = feedparser.parse(raw)
            for entry in parsed.entries[:12]:
                title = strip_html(getattr(entry, "title", ""))
                link = getattr(entry, "link", "").strip()
                if not title or not link:
                    continue
                summary = strip_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))
                if not summary or summary.lower() == title.lower():
                    summary = f"Reported by {source_name}. Open the original article to read full coverage."
                summary = truncate(summary, 220)
                entry_dt = parse_entry_time(entry)

                tokens = tokenize(title)
                merged = False
                for existing in cat_clusters:
                    if similarity(tokens, existing["_tokens"]) >= 0.55:
                        existing["clusterCount"] += 1
                        if source_name not in existing["sources"]:
                            existing["sources"].append(source_name)
                        existing["sourceLinks"].append({"name": source_name, "url": link})
                        existing["_tokens"] |= tokens
                        merged = True
                        break

                if not merged:
                    read_min = 2 if len(summary) < 160 else 3
                    cat_clusters.append({
                        "id": f"s-{today_str}-{len(collected_stories) + len(cat_clusters) + 1}",
                        "date": today_str,
                        "category": category,
                        "title": truncate(title, 120),
                        "summary": summary,
                        "why": f"Covering a developing {category.lower()} story tracked across {source_name}.",
                        "utcTime": entry_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "readMin": read_min,
                        "clusterCount": 1,
                        "url": link,
                        "sources": [source_name],
                        "sourceLinks": [{"name": source_name, "url": link}],
                        "_tokens": tokens,
                    })

        # Keep top clustered stories per category
        cat_clusters.sort(key=lambda s: (s["clusterCount"], s["utcTime"]), reverse=True)
        selected = cat_clusters[:MAX_STORIES_PER_CATEGORY]
        for item in selected:
            item.pop("_tokens", None)
            item["why"] = (
                f"Picked up by {item['clusterCount']} source(s) in {category.lower()} today. "
                "Follow the clustered links below for full context from each publisher."
            )
        collected_stories.extend(selected)
        source_counts[category] = len(selected)

    # Fallback: if network returned zero stories, keep existing edition intact
    if not collected_stories:
        existing = load_existing_edition(edition_path)
        if existing:
            print("[INFO] No new stories fetched; keeping existing edition.")
            return

    # Fetch trends from Google Trends RSS
    trends: List[dict] = []
    seen_topics: Set[str] = set()
    for platform_label, t_url in TRENDS_FEEDS:
        raw = fetch_rss_bytes(t_url)
        if not raw:
            continue
        parsed = feedparser.parse(raw)
        for entry in parsed.entries[:8]:
            topic = strip_html(getattr(entry, "title", ""))
            if not topic or topic.lower() in seen_topics:
                continue
            seen_topics.add(topic.lower())
            approx_traffic = strip_html(getattr(entry, "ht_approx_traffic", ""))
            link = getattr(entry, "link", "").strip()
            score = max(55, 98 - len(trends) * 6)
            why_text = (
                f"Trending search spike ({approx_traffic} searches)."
                if approx_traffic
                else "High search momentum detected in today's public trend feed."
            )
            trends.append({
                "rank": len(trends) + 1,
                "topic": truncate(topic, 45),
                "platform": platform_label,
                "score": score,
                "why": why_text,
                "url": link,
            })
            if len(trends) >= MAX_TRENDS:
                break
        if len(trends) >= MAX_TRENDS:
            break

    if not trends:
        trends = [
            {
                "rank": i + 1,
                "topic": truncate(" ".join(s["title"].split()[:5]), 40),
                "platform": s["category"] + " RSS",
                "score": max(60, 95 - i * 8),
                "why": f"One of today's most-covered headlines ({s['clusterCount']} source(s)).",
                "url": s.get("url", ""),
            }
            for i, s in enumerate(collected_stories[:4])
        ]

    # Build source mix percentages
    total_s = max(1, len(collected_stories))
    news_n = source_counts["World"] + source_counts["Business"] + source_counts["Sports"]
    tech_n = source_counts["Tech"]
    social_n = source_counts["Social"]
    p_news = round((news_n / total_s) * 100)
    p_tech = round((tech_n / total_s) * 100)
    p_social = max(0, 100 - p_news - p_tech)

    top_bullets = [s["title"] for s in collected_stories[:3]]
    if not top_bullets:
        top_bullets = ["Automated feed ran successfully; waiting for fresh headlines."]

    label_dt = now_utc.strftime("%A, %b %d, %Y")
    short_dt = now_utc.strftime("%b %d")

    edition = {
        "date": today_str,
        "label": label_dt,
        "short": short_dt,
        "updatedUtc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "headline": f"Daily briefing for {short_dt}: top world, tech, business, sports, and trend stories.",
        "bullets": top_bullets,
        "sourceMix": [
            {"label": "World / Business / Sports RSS", "pct": p_news, "color": "bg-indigo-500"},
            {"label": "Tech Publications RSS", "pct": p_tech, "color": "bg-violet-500"},
            {"label": "Reddit & Social Feeds", "pct": p_social, "color": "bg-orange-500"},
        ],
        "stories": collected_stories,
        "trends": trends,
    }

    edition_path.write_text(json.dumps(edition, indent=2, ensure_ascii=False), encoding="utf-8")

    # Update index.json listing every available date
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
    print(f"[OK] Saved {edition_path.name} with {len(collected_stories)} stories and {len(trends)} trends.")


if __name__ == "__main__":
    build_edition()
