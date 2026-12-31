#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Source Health Module
# Keeps sources.json: the last day each publisher gave something. A web that blocks the bot looks
# just like one without new papers, and nobody notices.
#

import json
from datetime import date, datetime, timezone

QUIET_DAYS = 7


class SourceHealth:
    def __init__(self, path="sources.json"):
        self.path = path

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                known = json.load(f)
        except (OSError, ValueError):
            return {}
        return known if isinstance(known, dict) else {}

    def update(self, working, today=None):
        """working: publisher -> whether it has given anything, new or not.

        Returns those that have been giving nothing for a week, only once each time it happens.
        The first time, the days count from today."""
        if not working:
            return []
        today = today or datetime.now(timezone.utc).date().isoformat()
        before, now, stopped = self.load(), {}, []
        for name, ok in sorted(working.items()):
            state = {"last": today, "warned": False} if ok or name not in before else dict(before[name])
            days = (date.fromisoformat(today) - date.fromisoformat(state["last"])).days
            if not ok:
                print(f"{name}: nothing to read, for {days} days")
            if days >= QUIET_DAYS and not state["warned"]:
                state["warned"] = True
                stopped.append(name)
            now[name] = state
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(now, f, ensure_ascii=False, indent=1)
            f.write("\n")
        return stopped
