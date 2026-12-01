"""Scheduled local Telegram delivery for fresh headlines and threshold-based macro alerts."""
from __future__ import annotations
import argparse
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from macro_global_intelligence import (
    fetch_news, build_news_digest, send_telegram_message,
    build_macro_snapshot, build_smart_alerts, build_smart_alert_message,
)
from macro_official_integrations import upcoming_calendar_alerts, build_calendar_alert_message

DB_PATH = Path("data/macro_news_telegram.sqlite3")


def main():
    parser = argparse.ArgumentParser(description="Daily Macro & Global Telegram intelligence worker")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--move-threshold", type=float, default=1.5,
                        help="Alert when daily asset move reaches this absolute percentage")
    args = parser.parse_args()
    if args.limit < 1 or args.hours < 1 or args.move_threshold <= 0:
        parser.error("--limit, --hours and --move-threshold must be positive")

    news = fetch_news(max_per_feed=max(3, min(args.limit, 20)))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=args.hours)
    fresh = []
    for item in news:
        try:
            published = datetime.fromisoformat(item["published_at"].replace("Z", "+00:00"))
            if published >= cutoff:
                fresh.append(item)
        except Exception:
            continue

    print("Fetching macro and cross-asset indicators for smart alert evaluation...")
    macro = build_macro_snapshot()
    alerts = build_smart_alerts(fresh, macro, args.move_threshold)
    calendar = macro.get("official_calendar", {})
    calendar_alerts = upcoming_calendar_alerts(calendar, hours=24)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as db:
        db.execute("CREATE TABLE IF NOT EXISTS sent_news(url TEXT PRIMARY KEY, sent_at TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS sent_alerts(alert_key TEXT PRIMARY KEY, sent_at TEXT NOT NULL)")
        known_news = {row[0] for row in db.execute("SELECT url FROM sent_news").fetchall()}
        known_alerts = {row[0] for row in db.execute("SELECT alert_key FROM sent_alerts").fetchall()}
        unseen_news = [item for item in fresh if item["url"] not in known_news][:args.limit]
        unseen_alerts = [item for item in alerts if item["key"] not in known_alerts][:20]
        unseen_calendar = [item for item in calendar_alerts if item["key"] not in known_alerts][:20]

        if not unseen_news and not unseen_alerts and not unseen_calendar:
            print("No fresh unseen headlines, smart alerts or upcoming official events; Telegram not sent.")
            return

        sent_at = datetime.now(timezone.utc).isoformat()
        if unseen_news:
            result = send_telegram_message(build_news_digest(unseen_news, args.limit))
            db.executemany("INSERT OR IGNORE INTO sent_news(url,sent_at) VALUES(?,?)",
                           [(item["url"], sent_at) for item in unseen_news])
            print(f"Sent {len(unseen_news)} fresh headlines in {result['sent_messages']} Telegram message(s).")

        if unseen_alerts:
            result = send_telegram_message(build_smart_alert_message(unseen_alerts, args.move_threshold))
            db.executemany("INSERT OR IGNORE INTO sent_alerts(alert_key,sent_at) VALUES(?,?)",
                           [(item["key"], sent_at) for item in unseen_alerts])
            print(f"Sent {len(unseen_alerts)} new smart alerts in {result['sent_messages']} Telegram message(s).")

        if unseen_calendar:
            result = send_telegram_message(build_calendar_alert_message(unseen_calendar))
            db.executemany("INSERT OR IGNORE INTO sent_alerts(alert_key,sent_at) VALUES(?,?)",
                           [(item["key"], sent_at) for item in unseen_calendar])
            print(f"Sent {len(unseen_calendar)} upcoming official calendar events in {result['sent_messages']} Telegram message(s).")


if __name__ == "__main__":
    main()
