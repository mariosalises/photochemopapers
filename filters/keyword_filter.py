#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Keyword Filter Module
# Configurable keyword-based filtering
#

from filters.text import compile_term, entry_text

# Short names shown for some keywords
TAGS = {
    "ruthenium": "Ru", "iridium": "Ir", "osmium": "Os", "platinum": "Pt", "rhenium": "Re",
    "photodynamic": "PDT", "photoactivated": "PACT", "photosensitizer": "PS", "photosensitiser": "PS",
    "singlet oxygen": "¹O₂", "reactive oxygen species": "ROS",
}


class KeywordFilter:
    def __init__(self, keywords_config):
        # Flatten keywords from grouped config
        self.keywords = []
        if isinstance(keywords_config, dict):
            for category, terms in keywords_config.items():
                if isinstance(terms, list):
                    self.keywords.extend(terms)
        elif isinstance(keywords_config, list):
            self.keywords = keywords_config
        self.regexes = {keyword: compile_term(keyword) for keyword in self.keywords}

    def matches(self, entry):
        """Check if entry matches any keyword in title or summary."""
        if "title" not in entry:
            return False
        text = entry_text(entry)
        return any(regex.search(text) for regex in self.regexes.values())

    def get_tags(self, entry):
        """Extract matching tags from entry."""
        text = entry_text(entry)
        found = [keyword for keyword, regex in self.regexes.items() if regex.search(text)]
        return sorted({TAGS.get(keyword.lower(), keyword) for keyword in found})
