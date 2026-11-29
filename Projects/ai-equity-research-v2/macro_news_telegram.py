"""Scheduled local Telegram delivery for fresh Macro & Global headlines."""
from __future__ import annotations
import argparse, sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from macro_global_intelligence import fetch_news, build_news_digest, send_telegram_message

DB_PATH = Path("data/macro_news_telegram.sqlite3")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args()
    news = fetch_news(max_per_feed=max(3, min(args.limit, 20)))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, args.hours))
    fresh = []
    for item in news:
        try:
            published = datetime.fromisoformat(item["published_at"].replace("Z", "+00:00"))
            if published >= cutoff: fresh.append(item)
        except Exception: continue
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as db:
        db.execute("CREATE TABLE IF NOT EXISTS sent_news(url TEXT PRIMARY KEY, sent_at TEXT NOT NULL)")
        known = {row[0] for row in db.execute("SELECT url FROM sent_news").fetchall()}
        unseen = [item for item in fresh if item["url"] not in known][:args.limit]
        if not unseen:
            print("No fresh, unseen news items; Telegram not sent.")
            return
        result = send_telegram_message(build_news_digest(unseen, args.limit))
        db.executemany("INSERT OR IGNORE INTO sent_news(url,sent_at) VALUES(?,?)",
            [(item["url"], datetime.now(timezone.utc).isoformat()) for item in unseen])
    print(f"Sent {len(unseen)} headlines in {result['sent_messages']} Telegram messages.")

if __name__ == "__main__":
    main()
