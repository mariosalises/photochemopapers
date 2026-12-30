#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Journal Module
# Finds out the name of the journal of an entry: each publisher puts it in a different place
#

import html
import re

# What publishers add to the name in the title of their feeds
NOISE = re.compile(
    r"^ScienceDirect Publication:\s*|^Wiley:\s*|^(RSC|Royal Society of Chemistry)\s*[-–:]\s*"
    r"|\s*[:|–-]?\s*\b(Table of Contents|Latest Articles|Latest Results|Advance Articles?|Current Issue|Early View|EarlyView)\b.*$"
    r"|\s*\((ACS|American Chemical Society)[^)]*\)\s*$|\s*[-–|]\s*nature\.com science feeds$",
    re.IGNORECASE,
)
MAX_LENGTH = 80


def _clean(name):
    name = re.sub(r"<[^>]+>", "", html.unescape(str(name or "")))
    name = " ".join(name.split())
    previous = None
    while previous != name:
        previous, name = name, NOISE.sub("", name).strip(" ,;:-–|")
    return name if len(name) <= MAX_LENGTH else ""


def journal_name(entry):
    """The journal, or "" if it cannot be told."""
    if "arxiv.org" in entry.get("link", ""):
        return "arXiv"
    for key in ("prism_publicationname",):
        if entry.get(key):
            return _clean(entry[key])
    match = re.search(r"Source:\s*(?:</b>)?\s*([^<\n]+)", entry.get("summary", ""))  # ScienceDirect
    if match:
        return _clean(re.sub(r",\s*(Volume|Part|Issue)\b.*$", "", match.group(1)))
    return _clean(entry.get("feed_title"))
