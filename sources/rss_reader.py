#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# RSS Reader Module
# Extracts RSS feed reading logic from papersbot.py
#

from urllib.parse import urlsplit

import feedparser

NAMES = {
    "feeds.rsc.org": "RSC", "www.nature.com": "Nature", "onlinelibrary.wiley.com": "Wiley", "rss.sciencedirect.com": "Elsevier",
    "www.cell.com": "Cell Press", "feeds.aps.org": "APS", "aip.scitation.org": "AIP", "www.thieme-connect.de": "Thieme",
    "link.springer.com": "Springer", "www.beilstein-journals.org": "Beilstein", "rss.arxiv.org": "arXiv", "chemrxiv.org": "ChemRxiv",
    "science.sciencemag.org": "Science", "advances.sciencemag.org": "Science Advances",
}


class RSSReader:
    def __init__(self, feeds_list):
        self.feeds = feeds_list
        self.working = {}  # publisher -> whether any of its feeds has given anything

    def get_entries(self):
        """Read all feeds and return a list of entries."""
        all_entries = []
        for feed_url in self.feeds:
            host = urlsplit(feed_url).hostname or feed_url
            name = NAMES.get(host, host)
            self.working.setdefault(name, False)
            try:
                parsed_feed = feedparser.parse(feed_url)
                for entry in parsed_feed.entries:
                    entry["feed_title"] = parsed_feed.feed.get("title", "")
                all_entries.extend(parsed_feed.entries)
                self.working[name] = self.working[name] or bool(parsed_feed.entries)
            except Exception as e:
                print(f"Error reading feed {feed_url}: {e}")
        return all_entries