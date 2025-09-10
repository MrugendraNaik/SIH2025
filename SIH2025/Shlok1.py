# Shlok1.py
import os
import sys
import json
import csv
import time
import requests
from pathlib import Path
from datetime import datetime, timezone, timedelta
try:
    from zoneinfo import ZoneInfo  # Python 3.9+
except ImportError:
    ZoneInfo = None  # Fallback: keep UTC or fixed offset

# -------------------------
# Configuration
# -------------------------
API_KEY = os.getenv("NEWSAPI_KEY", "ce516549b2a341febc179d5498ee4429").strip()

HEADLINES_URL = "https://newsapi.org/v2/top-headlines"
EVERYTHING_URL = "https://newsapi.org/v2/everything"

DEFAULT_SAVE_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_SAVE_DIR.mkdir(parents=True, exist_ok=True)

# --- Robust IST handling: try ZoneInfo, else use fixed +05:30 offset ---
def get_ist_tz():
    if ZoneInfo is not None:
        try:
            return ZoneInfo("Asia/Kolkata")
        except Exception:
            pass
    # Fallback to fixed offset if tz database is missing
    return timezone(timedelta(hours=5, minutes=30))

IST = get_ist_tz()

# -------------------------
# Helpers
# -------------------------
def to_ist(iso_ts: str) -> str:
    """Convert ISO8601 timestamp to IST-readable string; fallback to original."""
    try:
        dt = datetime.fromisoformat((iso_ts or "").replace("Z", "+00:00"))
        # If parsing failed above, it will throw; else convert
        dt = dt.astimezone(IST)
        return dt.strftime("%Y-%m-%d %H:%M:%S %Z")
    except Exception:
        return iso_ts or "N/A"

def normalize_articles(articles):
    rows = []
    for a in articles:
        rows.append({
            "title": a.get("title"),
            "source": (a.get("source") or {}).get("name"),
            "author": a.get("author"),
            "description": a.get("description"),
            "url": a.get("url"),
            "publishedAt_raw": a.get("publishedAt"),
            "publishedAt_local": to_ist(a.get("publishedAt")),
            "content": a.get("content"),
        })
    return rows

def save_outputs(rows, raw_json, save_dir=DEFAULT_SAVE_DIR):
    ts = datetime.now(IST).strftime("%Y%m%d_%H%M%S")
    json_path = save_dir / f"news_{ts}.json"
    csv_path = save_dir / f"news_{ts}.csv"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(raw_json, f, ensure_ascii=False, indent=2)

    if rows:
        fieldnames = list(rows[0].keys())
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
    else:
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["title","source","author","description","url","publishedAt_raw","publishedAt_local","content"])

    return json_path, csv_path

def print_results(rows, limit=10):
    if not rows:
        print("No articles found.")
        return
    for i, r in enumerate(rows[:limit], start=1):
        print(f"{i}. {r['title'] or '(no title)'}")
        print(f"   Source      : {r['source'] or 'N/A'}")
        print(f"   Author      : {r['author'] or 'N/A'}")
        print(f"   Published   : {r['publishedAt_local'] or r['publishedAt_raw'] or 'N/A'}")
        print(f"   URL         : {r['url'] or 'N/A'}\n")

def call_newsapi(url, params):
    headers = {"X-Api-Key": API_KEY}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=20)
    except requests.exceptions.RequestException as e:
        print("Network error:", e)
        sys.exit(1)

    if resp.status_code == 401:
        print("Error 401: Unauthorized. Check your API key.")
        sys.exit(1)
    if resp.status_code == 429:
        print("Error 429: Rate limit exceeded. Try again later or reduce frequency.")
        sys.exit(1)
    if resp.status_code >= 400:
        print(f"HTTP {resp.status_code}: {resp.text}")
        sys.exit(1)

    data = resp.json()
    if data.get("status") != "ok":
        print("NewsAPI error:", data)
        sys.exit(1)
    return data

# -------------------------
# Interactive CLI
# -------------------------
def main():
    if not API_KEY or API_KEY.lower().startswith("your_") or len(API_KEY) < 10:
        print("⚠️  Missing/invalid API key. Set NEWSAPI_KEY env var or edit API_KEY in this file.")
        sys.exit(1)

    print("Choose mode:")
    print("  1) Top Headlines (by country/category)")
    print("  2) Keyword Search (Everything)")
    choice = input("Enter 1 or 2: ").strip()

    if choice == "1":
        country = input("Country code (e.g., us, in, gb) [default: us]: ").strip() or "us"
        category = input("Category (business, entertainment, general, health, science, sports, technology) [default: technology]: ").strip() or "technology"
        page_size = input("How many results? [default: 20, max 100]: ").strip() or "20"
        try:
            page_size = max(1, min(100, int(page_size)))
        except ValueError:
            page_size = 20

        params = {"country": country, "category": category, "pageSize": page_size}
        print("\nFetching top headlines...")
        data = call_newsapi(HEADLINES_URL, params)

    elif choice == "2":
        q = input("Keyword(s) (e.g., 'artificial intelligence'): ").strip()
        if not q:
            print("Keyword cannot be empty.")
            sys.exit(1)
        language = input("Language (en, hi, etc.) [default: en]: ").strip() or "en"
        sort_by = input("Sort by (publishedAt, relevancy, popularity) [default: publishedAt]: ").strip() or "publishedAt"
        page_size = input("How many results? [default: 50, max 100]: ").strip() or "50"
        try:
            page_size = max(1, min(100, int(page_size)))
        except ValueError:
            page_size = 50

        params = {"q": q, "language": language, "sortBy": sort_by, "pageSize": page_size}
        print("\nSearching articles...")
        data = call_newsapi(EVERYTHING_URL, params)

    else:
        print("Invalid choice. Please run again and enter 1 or 2.")
        sys.exit(1)

    articles = data.get("articles", [])
    rows = normalize_articles(articles)
    print_results(rows, limit=min(10, len(rows)))
    jpath, cpath = save_outputs(rows, data)
    print(f"\nSaved raw JSON to: {jpath}")
    print(f"Saved CSV to     : {cpath}")
    print("\nDone.")

if __name__ == "__main__":
    main()
