#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Crossref Reader Module
# New papers of the publishers whose web does not let a program read its feeds. Publishers register
# every paper in Crossref when it comes out, and its API is open.
#

import re
import time
from datetime import datetime, timedelta, timezone

import feedparser
import requests

API = "https://api.crossref.org/works"
FIELDS = "DOI,title,abstract,container-title,created"
ROWS, MAX_PAGES = 1000, 6


def _tidy(text):
    """One line. Crossref puts line breaks around the tags: "Ru\n  <sup>II</sup>\n  complexes"."""
    text = re.sub(r"\s*\n\s*(?=<su[bp]>)", "", str(text or ""))
    text = re.sub(r"(?<=[-(\[\u2010-\u2015])\s*\n\s*(?=<\w)", "", text)
    text = re.sub(r"(?<=>)\s*\n\s*(?=[-)\],.:;\u2010-\u2015])", "", text)
    return " ".join(text.split())


class CrossrefReader:
    def __init__(self, sources):
        """sources: [{name, prefix, days}], from config.yml. prefix is how all the DOIs of a publisher begin."""
        self.sources = sources or []
        self.working = {}  # name -> whether it has given anything

    def get_entries(self):
        entries = []
        for source in self.sources:
            found = []
            try:
                found = self._read(source)
            except (requests.RequestException, ValueError, KeyError) as e:
                print(f"Error reading {source['name']} from Crossref: {e}")
            print(f"{source['name']}: {len(found)} papers in Crossref")
            self.working[source["name"]] = bool(found)
            entries.extend(found)
        return entries

    def _read(self, source):
        since = datetime.now(timezone.utc) - timedelta(days=source.get("days", 8))
        rules = f"prefix:{source['prefix']},type:journal-article,from-created-date:{since:%Y-%m-%d}"
        entries, cursor = [], "*"
        for _ in range(MAX_PAGES):
            message = self._ask({"filter": rules, "select": FIELDS, "rows": ROWS, "cursor": cursor})
            items = message["items"]
            entries.extend(filter(None, map(self._entry, items)))
            cursor = message.get("next-cursor")
            if len(items) < ROWS or not cursor:
                break
        return entries

    @staticmethod
    def _ask(params):
        for wait in (5, 20, None):
            response = requests.get(API, params=params, timeout=60)
            if wait is None or response.status_code != 429 and response.status_code < 500:
                break
            time.sleep(wait)
        response.raise_for_status()
        return response.json()["message"]

    @staticmethod
    def _entry(item):
        """As feedparser would give it."""
        title = _tidy((item.get("title") or [""])[0])
        if not title:
            return None
        # The same address the feeds of the ACS had, so that what was already sent is not sent again.
        link = f"http://dx.doi.org/{item['DOI']}"
        abstract = re.sub(r"^\s*<jats:title>[^<]*</jats:title>", "", item.get("abstract") or "")
        created = datetime.fromisoformat(item["created"]["date-time"].replace("Z", "+00:00"))
        return feedparser.FeedParserDict(
            id=link, link=link, title=title, summary=_tidy(re.sub(r"</?jats:(?!su[bp])[^>]*>", " ", abstract).replace("jats:", "")),
            prism_publicationname=_tidy((item.get("container-title") or [""])[0]), published_parsed=created.utctimetuple())
