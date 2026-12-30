#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Telegram digests based on scored papers
#

import argparse
from datetime import datetime, timedelta, timezone

from outputs.telegram import TelegramPublisher
from papersbot import PapersBot


DIGEST_CONFIG = {
    "weekly": {
        "title": "🧪 Top papers de la semana",
        "lookback_days": 7,
        "default_top_n": 10,
        "config_key": "weekly_digest",
        "pin": True,
    },
    "daily": {
        "title": "🧪 Papers destacados del día",
        "lookback_days": 1,
        "default_top_n": 5,
        "config_key": "daily_digest",
        "pin": False,
    },
}


def posted_recently(messages, deduplicator, cadence, now=None):
    """Papers the bot has sent during the last day or week.

    It goes by when they were sent and not by their date, which many journals do not give."""
    now = now or datetime.now(timezone.utc)
    threshold = now - timedelta(days=DIGEST_CONFIG[cadence]["lookback_days"])
    return [message for message in messages if deduplicator.posted_since(message["entry_id"], threshold)]


def build_digest_text(messages, top_n, cadence):
    title = DIGEST_CONFIG[cadence]["title"]
    lines = [
        title,
        "",
        f"Selección automática según el scoring actual. Top {len(messages)}:",
    ]

    for index, message in enumerate(messages[:top_n], start=1):
        lines.extend(
            [
                "",
                f"{index}. {message['title']}",
            ]
        )
        if message.get("source"):
            lines.append(f"📖 {message['source']}")
        lines.append(f"🔗 {message['link']}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cadence", choices=sorted(DIGEST_CONFIG.keys()), required=True)
    args = parser.parse_args()

    bot = PapersBot(dry_run=True)
    config = bot.config
    digest_cfg = DIGEST_CONFIG[args.cadence]
    cadence_config = config.get(digest_cfg["config_key"], {}) if isinstance(config, dict) else {}
    top_n = cadence_config.get("top_n", digest_cfg["default_top_n"])
    telegram_config = config.get("telegram", {}) if isinstance(config, dict) else {}
    pin_weekly_summary = telegram_config.get("pin_weekly_summary", False)

    messages = bot.get_candidate_messages(exclude_posted=False)
    recent_messages = posted_recently(messages, bot.deduplicator, args.cadence)
    ranked_messages = bot.sort_messages_by_score(recent_messages)[:top_n]

    if not ranked_messages:
        print(f"No {args.cadence} digest candidates found.")
        return

    publisher = TelegramPublisher(config)
    result = publisher.publish_text(build_digest_text(ranked_messages, top_n, args.cadence))
    message_id = result.get("message_id") if isinstance(result, dict) else None

    if args.cadence == "weekly" and digest_cfg["pin"] and pin_weekly_summary and message_id is not None:
        publisher.pin_message(message_id)


if __name__ == "__main__":
    main()
