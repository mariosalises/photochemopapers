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
from sources import crossref_reader
from sources.crossref_reader import CrossrefReader
from sources.journal import journal_name
from storage.archive import Archive
from storage.deduplicator import Deduplicator
from storage.health import SourceHealth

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
        monkeypatch.setattr(papersbot, "Archive", lambda: Archive(str(tmp_path / "papers.json")))
        monkeypatch.setattr(papersbot.time, "sleep", lambda _: None)
        made = papersbot.PapersBot(**{"dry_run": False, **options})
        monkeypatch.setattr(made, "health", SourceHealth(str(tmp_path / "sources.json")))
        made.reader = SimpleNamespace(get_entries=lambda: entries, working={"ACS": bool(entries)})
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


def test_what_is_sent_is_left_in_the_archive(bot, tmp_path):
    archive = Archive(str(tmp_path / "papers.json"))
    old = datetime.now(timezone.utc) - timedelta(days=200)
    archive.add({"entry_id": "old", "title": "Old", "link": "https://example.com/old"}, old)
    bot(Channel(works=False), [entry(1)]).run()
    assert [p["id"] for p in archive.load()] == ["old"]  # not sent: not there
    bot(Channel(), [entry(1, "PDT of cancer", feed_title="ACS Nano: Latest Articles (ACS Publications)")]).run()
    [paper] = archive.load()
    assert paper["title"] == "PDT of cancer" and paper["journal"] == "ACS Nano" and paper["score"] > 0
    assert {"phototherapy", "cancer"} <= set(paper["topics"]) and datetime.fromisoformat(paper["sent_at"])
    bot(None, [entry(2)], dry_run=True).run()
    assert len(archive.load()) == 1


@pytest.mark.parametrize("data, name", [
    ({"prism_publicationname": "Chemical Science", "feed_title": "RSC"}, "Chemical Science"),
    ({"summary": "<p>Publication date: 1 March 2027</p><p><b>Source:</b> Coordination Chemistry Reviews, Volume 5</p>"}, "Coordination Chemistry Reviews"),
    ({"feed_title": "Wiley: Angewandte Chemie International Edition: Table of Contents"}, "Angewandte Chemie International Edition"),
    ({"feed_title": "ScienceDirect Publication: Dyes and Pigments"}, "Dyes and Pigments"),
    ({"link": "https://arxiv.org/abs/2612.1", "feed_title": "physics updates"}, "arXiv"),
    ({}, ""),
])
def test_journal(data, name):
    assert journal_name(data) == name


def work(n, **data):
    return {"DOI": f"10.1021/acs.inorgchem.{n}", "title": ["Ru\n   <sup>II</sup>\n   Complexes\nfor Photodynamic Therapy"], "container-title": ["ACS Applied Materials &amp; Interfaces"],
            "abstract": "<jats:title>Abstract</jats:title>\n <jats:p>Two <jats:italic>new</jats:italic> agents.</jats:p>", "created": {"date-time": "2026-12-29T10:00:00Z"}, **data}


def answers(monkeypatch, *replies):
    asked, replies = [], iter(replies)

    def get(url, params, timeout):
        asked.append(params)
        status, items = next(replies)

        def fail():
            if status >= 400:
                raise crossref_reader.requests.HTTPError(str(status))
        return SimpleNamespace(status_code=status, raise_for_status=fail, json=lambda: {"message": {"items": items, "next-cursor": "more"}})

    monkeypatch.setattr(crossref_reader.requests, "get", get)
    monkeypatch.setattr(crossref_reader.time, "sleep", lambda seconds: None)
    return asked


def test_papers_from_crossref(monkeypatch, bot, tmp_path):
    monkeypatch.setattr(crossref_reader, "ROWS", 2)
    asked = answers(monkeypatch, (429, []), (200, [work(1), work(2, title=[])]), (200, [work(3)]))
    reader = CrossrefReader([{"name": "ACS", "prefix": "10.1021"}])
    entries = reader.get_entries()
    assert [e.id for e in entries] == ["http://dx.doi.org/10.1021/acs.inorgchem.1", "http://dx.doi.org/10.1021/acs.inorgchem.3"]  # as in the old feeds
    assert asked[0]["filter"].startswith("prefix:10.1021,type:journal-article,from-created-date:20") and asked[2]["cursor"] == "more"
    assert entries[0].title == "Ru<sup>II</sup> Complexes for Photodynamic Therapy" and entries[0].summary == "Two new agents."
    assert reader.working == {"ACS": True} and journal_name(entries[0]) == "ACS Applied Materials & Interfaces"
    message = bot(Channel(), entries)._build_message(entries[0])
    assert message["published_at"].startswith("2026-12-29") and message["title"] == entries[0].title


def test_a_failure_in_crossref_does_not_stop_the_rest(monkeypatch):
    answers(monkeypatch, (500, []), (500, []), (500, []))
    reader = CrossrefReader([{"name": "ACS", "prefix": "10.1021"}])
    assert reader.get_entries() == [] and reader.working == {"ACS": False}


def test_a_publisher_that_stops_is_told_once(tmp_path):
    health = SourceHealth(str(tmp_path / "sources.json"))
    assert health.update({"ACS": True, "New": False}, "2026-12-01") == []
    assert health.update({"ACS": False, "New": True}, "2026-12-07") == []
    assert health.update({"ACS": False, "New": True}, "2026-12-08") == ["ACS"]
    assert health.update({"ACS": False, "New": True}, "2026-12-09") == []
    assert health.update({"ACS": True}, "2026-12-10") == []
    assert health.load() == {"ACS": {"last": "2026-12-10", "warned": False}}
    assert health.update({"ACS": False}, "2026-12-17") == ["ACS"]


def test_the_run_fails_after_sending_if_a_publisher_stops(bot, tmp_path):
    channel = Channel()
    made = bot(channel, [entry(1)])
    made.health.update({"RSC": True}, "2026-01-01")
    made.reader.working = {"RSC": False}
    with pytest.raises(SystemExit, match="RSC"):
        made.run()
    assert channel.sent == ["Photodynamic therapy"]
    made.run()


def test_only_the_first_of_each_run_rings(bot, monkeypatch):
    from outputs import telegram
    monkeypatch.setenv("TELEGRAM_TOKEN", "x")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    sent = []

    def post(url, data, timeout):
        sent.append(data["disable_notification"])
        if len(sent) == 1:
            raise telegram.requests.ConnectionError("down")
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {})

    monkeypatch.setattr(telegram.requests, "post", post)
    bot(telegram.TelegramPublisher({}), [entry(1), entry(2), entry(3)]).run()
    assert sent == [False, False, True]  # the first one did not arrive, so the second rings
