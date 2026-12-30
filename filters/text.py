#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# How the terms of config.yml are looked up in a paper
#

import re
import unicodedata

from bs4 import BeautifulSoup

# Metals that also count when only their symbol is given, as in "Ru(II)", "Ir( iii )", "PtIV" or "Os-based"
METALS = {"ruthenium": "Ru", "iridium": "Ir", "osmium": "Os", "platinum": "Pt", "rhenium": "Re"}

# Special term for config.yml: any transition metal with its oxidation state, as in "Cu(II)" or "gold(I)"
ANY_METAL = "METAL(II)"
_ALL_METALS = (
    "Ti V Cr Mn Fe Co Ni Cu Zn Mo Ru Rh Pd Ag W Re Os Ir Pt Au "
    "titanium vanadium chromium manganese iron cobalt nickel copper zinc molybdenum ruthenium "
    "rhodium palladium silver tungsten rhenium osmium iridium platinum gold"
).split()
_STATE = r"(?i:0|i{1,3}|iv|vi{0,3})"


def clean(text):
    """Plain text: no HTML, ordinary hyphens, and superscripts as normal characters (Ruᴵᴵ -> RuII)."""
    if not text:
        return ""
    if "<" in text or "&" in text:
        text = BeautifulSoup(text, "html.parser").get_text()
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[\u2010-\u2015\u2212]", "-", text)


def entry_text(entry):
    """Title and summary, ready to look for terms in them."""
    return clean(entry.get("title", "")) + " \n " + clean(entry.get("summary", ""))


def compile_term(term):
    """Regex for one term.

    - Plurals count too: "photosensitizer" also finds "photosensitizers", and "complex", "complexes".
    - A space and a hyphen are the same: "cell line" also finds "cell-line".
    - Short acronyms (PDT, PACT, ROS) must be in capitals, so that they are not taken for other words.
    """
    if term == ANY_METAL:
        metals = "|".join(m if len(m) < 3 else f"(?i:{m})" for m in _ALL_METALS)
        return re.compile(rf"(?<!\w)(?:{metals})\s?\(\s*{_STATE}\s*\)")

    words = [re.escape(word) for word in re.split(r"[\s-]+", term)]
    last = words[-1]
    if term.isupper() and len(term) <= 5:
        return re.compile(rf"(?<!\w){last}(?!\w)")
    if last[-1].isalpha() and len(last) > 3:
        words[-1] = last[:-1] + "(?:y|ies)" if last.endswith("y") else last + "(?:s|es)?"
    pattern = "(?i:" + r"[\s-]+".join(words) + ")"
    symbol = METALS.get(term.lower())
    if symbol:
        pattern = rf"(?:{pattern}|{symbol}(?:\s?\(\s*{_STATE}\s*\)|(?:I{{1,3}}|IV|VI?)(?!\w)|-based|\s(?i:complex)))"
        return re.compile(rf"(?<!\w){pattern}")
    return re.compile(rf"(?<!\w){pattern}(?!\w)")
