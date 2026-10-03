from datetime import datetime, timedelta, timezone
import tempfile
import unittest
from pathlib import Path

from pilot.news_context import (FeedSource, NewsError, parse_feed, resolve_entities,
                                validate_assessment, validate_source_url)
from pilot.research_supervisor import SupervisorStore


UTC = timezone.utc


def source(**changes):
    values = {"source_id": "official", "publisher": "Official Wire",
              "url": "https://news.example.test/feed.xml",
              "allowed_hosts": ("news.example.test",), "max_items": 5}
    values.update(changes)
    return FeedSource(**values)


def rss(items):
    return ("<?xml version='1.0'?><rss><channel>" + "".join(items) +
            "</channel></rss>").encode()


class NewsContextTests(unittest.TestCase):
    def test_feed_preserves_unknown_dates_and_receipt_availability(self):
        received = datetime(2026, 10, 2, 12, tzinfo=UTC)
        rows = parse_feed(rss(["<item><guid>one</guid><title>Chip update</title>"
                               "<description>Publisher summary</description>"
                               "<pubDate>unknown</pubDate></item>"]), source(), received)
        self.assertEqual(rows[0]["published_at"], None)
        self.assertEqual(rows[0]["first_received_at"], received.isoformat())
        self.assertEqual(rows[0]["available_at"], received.isoformat())

    def test_later_publisher_time_cannot_backdate_availability(self):
        received = datetime(2026, 10, 2, 12, tzinfo=UTC)
        rows = parse_feed(rss(["<item><guid>one</guid><title>Update</title>"
                               "<pubDate>2026-10-03T12:00:00Z</pubDate></item>"]), source(), received)
        self.assertEqual(rows[0]["available_at"], "2026-10-03T12:00:00+00:00")

    def test_non_feed_dtd_and_entity_documents_are_rejected(self):
        with self.assertRaisesRegex(NewsError, "recognized"):
            parse_feed(b"<html><body>not a feed</body></html>", source(), datetime.now(UTC))
        with self.assertRaisesRegex(NewsError, "DTD"):
            parse_feed(b"<!DOCTYPE rss [<!ENTITY x SYSTEM 'file:///x'>]><rss/>",
                       source(), datetime.now(UTC))

    def test_atom_tombstone_is_recorded_as_retraction(self):
        feed = b"<feed xmlns='http://www.w3.org/2005/Atom' xmlns:at='http://purl.org/atompub/tombstones/1.0'><at:deleted-entry ref='old-id'/></feed>"
        row = parse_feed(feed, source(), datetime.now(UTC))[0]
        self.assertTrue(row["retracted"])
        self.assertEqual(row["logical_id"], "old-id")

    def test_source_guard_rejects_credentials_private_and_secret_queries(self):
        with self.assertRaises(NewsError):
            validate_source_url("https://user:pass@news.example.test/feed", ("news.example.test",))
        with self.assertRaises(NewsError):
            validate_source_url("https://127.0.0.1/feed", ("127.0.0.1",))
        with self.assertRaisesRegex(NewsError, "secret"):
            validate_source_url("https://news.example.test/feed?api_key=secret", ("news.example.test",))

    def test_entity_resolution_requires_alias_cashtag_or_explicit_bare_ticker(self):
        mapping = {"Apple": {"aliases": ["Apple Inc"], "tickers": ["AAPL"],
                             "sectors": ["technology"]},
                   "Ambiguous": {"aliases": ["IT"], "tickers": ["IT"],
                                 "sectors": ["technology"]},
                   "Microsoft": {"aliases": [], "tickers": ["MSFT"],
                                 "sectors": ["technology"], "allow_bare_ticker": True}}
        entities, _ = resolve_entities("AAPL and IT rose", "ordinary prose", mapping)
        self.assertEqual(entities, ())
        entities, sectors = resolve_entities("$AAPL and MSFT rose", "", mapping)
        self.assertEqual(entities, ("Apple", "Microsoft"))
        self.assertEqual(sectors, ("technology",))

    def test_duplicate_does_not_refresh_and_revision_is_linked_for_as_of(self):
        first = datetime(2026, 10, 2, 12, tzinfo=UTC)
        original = parse_feed(rss(["<item><guid>one</guid><title>Original</title></item>"]), source(), first)
        with tempfile.TemporaryDirectory() as directory:
            with SupervisorStore(Path(directory) / "m7.sqlite") as store:
                saved = store.ingest_documents(original)[0]
                duplicate = parse_feed(rss(["<item><guid>one</guid><title>Original</title></item>"]),
                                       source(), first + timedelta(hours=2))
                repeated = store.ingest_documents(duplicate)[0]
                self.assertEqual(repeated["first_received_at"], saved["first_received_at"])
                revision = parse_feed(rss(["<item><guid>one</guid><title>Corrected</title></item>"]),
                                      source(), first + timedelta(hours=3))
                newer = store.ingest_documents(revision)[0]
                self.assertEqual(newer["version"], 2)
                self.assertEqual(newer["supersedes"], saved["evidence_id"])
                repeated_content = parse_feed(
                    rss(["<item><guid>one</guid><title>Original</title></item>"]),
                    source(), first + timedelta(hours=4))
                third = store.ingest_documents(repeated_content)[0]
                self.assertEqual(third["version"], 3)
                self.assertEqual(third["supersedes"], newer["evidence_id"])
                self.assertEqual(store.documents_as_of(first + timedelta(hours=1))[0]["version"], 1)
                self.assertEqual(store.documents_as_of(first + timedelta(hours=3, minutes=30))[0]["version"], 2)
                self.assertEqual(store.documents_as_of(first + timedelta(hours=5))[0]["version"], 3)

    def test_assessment_schema_citations_retractions_and_freshness_are_enforced(self):
        as_of = datetime(2026, 10, 2, 12, tzinfo=UTC)
        doc = {"evidence_id": "e1", "available_at": as_of.isoformat(),
               "first_received_at": as_of.isoformat(), "published_at": as_of.isoformat(),
               "event_at": None, "source_id": "wire", "retracted": False}
        payload = {"direction": "bullish", "horizon": "days", "uncertainty": "medium",
                   "relevance": "Qualitative context only", "entities": ["Apple"],
                   "sectors": ["technology"],
                   "claims": [{"kind": "interpretation", "text": "May support sentiment",
                               "evidence_ids": ["e1"]}], "evidence_ids": ["e1"],
                   "contradictory_evidence_ids": [], "stale": False}
        mapping = {"Apple": {"sectors": ["technology"]}}
        assessment = validate_assessment(payload, {"e1": doc}, as_of=as_of, entity_map=mapping)
        self.assertFalse(assessment.stale)
        with self.assertRaisesRegex(NewsError, "strict schema"):
            validate_assessment({**payload, "tool": "trade"}, {"e1": doc}, as_of=as_of,
                                entity_map=mapping)
        with self.assertRaisesRegex(NewsError, "retracted"):
            validate_assessment(payload, {"e1": {**doc, "retracted": True}}, as_of=as_of,
                                entity_map=mapping)
        with self.assertRaisesRegex(NewsError, "directional"):
            validate_assessment({**payload, "evidence_ids": [], "claims": []}, {}, as_of=as_of,
                                entity_map=mapping)
        with self.assertRaisesRegex(NewsError, "stale"):
            validate_assessment(payload, {"e1": {**doc, "published_at": (as_of-timedelta(days=3)).isoformat()}},
                                as_of=as_of, entity_map=mapping)


if __name__ == "__main__":
    unittest.main()
