#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Deduplicator Module
# Handles posted.dat for deduplication
#

from datetime import datetime, timezone


class Deduplicator:
    def __init__(self, posted_file="posted.dat"):
        self.posted_file = posted_file
        self.posted = self._load_posted()

    def _load_posted(self):
        """Load already posted URLs, with the time of each one ("" if unknown)."""
        try:
            with open(self.posted_file, "r") as f:
                lines = f.read().splitlines()
        except OSError:
            return {}
        # Each line is the URL, a tab and when it was posted. Old lines only have the URL.
        return {url: when for url, _, when in (line.partition("\t") for line in lines)}

    def is_posted(self, url):
        """Check if URL has been posted."""
        return url in self.posted

    def posted_since(self, url, threshold):
        """Check if URL was posted after that time."""
        when = self.posted.get(url)
        return bool(when) and datetime.fromisoformat(when) >= threshold

    def mark_posted(self, url):
        """Mark URL as posted."""
        when = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(self.posted_file, "a+") as f:
            print(url, when, sep="\t", file=f)
        self.posted[url] = when
