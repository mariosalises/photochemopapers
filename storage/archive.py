#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Archive Module
# Keeps papers.json: the papers sent lately, with their data, for other programs to read
#

import json
import os
from datetime import datetime, timedelta, timezone

KEEP_DAYS = 120


class Archive:
    def __init__(self, path="papers.json"):
        self.path = path

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                papers = json.load(f)
        except (OSError, ValueError):
            return []
        return papers if isinstance(papers, list) else []

    def add(self, message, sent_at=None):
        """Add a paper that has just been sent, and forget the old ones."""
        sent_at = sent_at or datetime.now(timezone.utc)
        oldest = (sent_at - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
        papers = [p for p in self.load() if p["id"] != message["entry_id"] and p["sent_at"] >= oldest]
        papers.append({
            "id": message["entry_id"],
            "title": message["title"],
            "journal": message.get("journal", ""),
            "link": message["link"],
            "topics": sorted(message.get("score_contexts", [])),
            "score": message.get("score", 0),
            "sent_at": sent_at.isoformat(timespec="seconds"),
        })
        # One paper per line, so that each run only adds a few lines to the history. Written apart
        # first: a run that is cut short must not leave half a file.
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as f:
            f.write("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in papers) + "\n]\n")
        os.replace(temporary, self.path)
