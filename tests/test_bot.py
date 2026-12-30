from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import feedparser
import pytest
import yaml

import papersbot
import telegram_digest
from filters.keyword_filter import KeywordFilter
from filters.scoring import RuleBasedScorer
from filters.text import ANY_METAL, compile_term
from outputs.console import ConsolePublisher
from storage.deduplicator import Deduplicator

with open("config.yml") as f:
    CONFIG = yaml.safe_load(f)
FILTER, SCORER = KeywordFilter(CONFIG["keywords"]), RuleBasedScorer(CONFIG["scoring"])


@pytest.mark.parametrize("term, text, found", [
    ("photosensitizer", "New photosensitizers", True),
    ("metal complex", "Metal complexes", True),
    ("cell line", "cancer cell-lines", True),
    ("PACT", "PACT agents", True),
    ("PACT", "the impact of a pact", False),
    ("ROS", "ROS-responsive", True),
    ("cancer", "anticancer", False),
    ("ruthenium", "Ru(II) polypyridyl", True),
    ("ruthenium", "Ru( ii ) arene", True),
    ("ruthenium", "RuO2 films", False),
    ("rhenium", "Re-evaluation of", False),
    ("osmium", "Os-based drugs", True),
    ("iridium", "their first review", False),
    (ANY_METAL, "a gold(I) carbene", True),
    (ANY_METAL, "Cu( ii ) and Zn(II)", True),
    (ANY_METAL, "Table (II)", False),
])
def test_terms(term, text, found):
    assert bool(compile_term(term).search(text)) is found


def published(title, summary=""):
    entry = feedparser.FeedParserDict(title=title, summary=summary)
    return FILTER.matches(entry) and not SCORER.is_directly_excluded(entry) and SCORER.is_relevant(SCORER.score_entry(entry))


@pytest.mark.parametrize("title", [
    "Doubly Twisted BOPYINs Photosensitizers for Type-I/II Photodynamic Therapy",
    "Nickel(II) complex effects on apoptosis in prostate cancer cells",
    "Substituent-dependent antiproliferative activity of mixed-ligand Cu( ii ) complexes",
    "Electronic structure and nitric oxide photorelease in dppz-containing ruthenium nitrosyl complexes",
    "Ru<sup>II</sup> polypyridyl complexes for PACT",
])
def test_on_topic(title):
    assert published(title)


@pytest.mark.parametrize("title", [
    "PARP inhibitors induce centromeric DNA rearrangements in cancer",
    "Recent advances in osmium catalysts for water electrolysis",
    "ROS-responsive hydrogel to ameliorate acute radiation enteritis",
    "Anomalous magneto-optical response at RuO2/WSe2 van der Waals interface",
    "Correction to “Melanoma Photodynamic Therapy”",
])
def test_off_topic(title):
    assert not published(title)


class Channel:
    def __init__(self, works=True):
        self.works, self.sent = works, []

    def publish(self, message):
        if not self.works:
            raise ConnectionError("x")
        self.sent.append(message["title"])


@pytest.fixture
def bot(tmp_path, monkeypatch):
    def make(channel, entries, **options):
        publishers = [ConsolePublisher()] + ([channel] if channel else [])
        monkeypatch.setattr(papersbot, "build_publishers", lambda *_: publishers)
        monkeypatch.setattr(papersbot, "Deduplicator", lambda: Deduplicator(str(tmp_path / "posted.dat")))
        monkeypatch.setattr(papersbot.time, "sleep", lambda _: None)
        made = papersbot.PapersBot(**{"dry_run": False, **options})
        made.reader = SimpleNamespace(get_entries=lambda: entries)
        return made
    return make


def entry(n, title="Photodynamic therapy", **data):
    link = f"https://example.com/{n}"
    return feedparser.FeedParserDict({"title": title, "id": link, "link": link, **data})


def test_a_failed_paper_is_tried_again(bot):
    bot(Channel(works=False), [entry(1)]).run()
    channel = Channel()
    bot(channel, [entry(1)]).run()
    bot(channel, [entry(1)]).run()
    assert channel.sent == ["Photodynamic therapy"]


def test_best_first_and_links_in_the_blacklist_left_out(bot):
    channel = Channel()
    blocked = entry(3, link="https://www.onlinelibrary.wiley.com/doi/1")
    bot(channel, [entry(1), entry(2, "PDT with photosensitizers against cancer"), blocked]).run()
    assert channel.sent == ["PDT with photosensitizers against cancer", "Photodynamic therapy"]


def test_a_dry_run_leaves_no_trace(bot, tmp_path):
    bot(None, [entry(1)], dry_run=True).run()
    assert not (tmp_path / "posted.dat").exists()


def test_without_outputs_the_run_fails(bot):
    with pytest.raises(SystemExit):
        bot(None, [entry(1)])


def test_digest_takes_what_was_sent_lately(tmp_path):
    now = datetime(2026, 12, 30, 20, tzinfo=timezone.utc)
    lines = ["old", f"a\t{(now - timedelta(hours=5)).isoformat()}", f"b\t{(now - timedelta(days=3)).isoformat()}"]
    (tmp_path / "posted.dat").write_text("\n".join(lines) + "\n")
    store = Deduplicator(str(tmp_path / "posted.dat"))
    messages = [{"entry_id": key} for key in ("old", "a", "b", "never")]
    assert store.is_posted("old") and not store.is_posted("never")
    assert telegram_digest.posted_recently(messages, store, "daily", now) == [{"entry_id": "a"}]
    assert telegram_digest.posted_recently(messages, store, "weekly", now) == [{"entry_id": "a"}, {"entry_id": "b"}]
