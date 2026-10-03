"""Bounded public-feed ingestion and typed news/context research records.

This module reads configured RSS/Atom metadata only.  It never crawls article
links, loads credentials, or supplies executable trading instructions.
"""

from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import math
import multiprocessing
import queue
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Mapping, Sequence


SCHEMA_VERSION = 1
MAX_TITLE_CHARS = 500
MAX_SUMMARY_CHARS = 2_000
DIRECTIONS = frozenset({"bullish", "bearish", "neutral", "mixed", "unknown"})
HORIZONS = frozenset({"intraday", "days", "weeks", "long_term", "unknown"})
CLAIM_KINDS = frozenset({"fact", "attributed_claim", "interpretation"})
UNCERTAINTIES = frozenset({"low", "medium", "high", "unknown"})
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"(?<![A-Z0-9])[A-Z][A-Z0-9.]{0,7}(?![A-Z0-9])")


class NewsError(ValueError):
    """Raised for unsafe sources, malformed feeds, or invalid assessments."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise NewsError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def parse_timestamp(value: str | None) -> str | None:
    """Parse common feed dates.  Missing/unparseable values remain unknown."""

    if not value or not str(value).strip():
        return None
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(text)
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return iso_utc(parsed)


def strict_json(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise NewsError(f"value is not strict JSON: {exc}") from exc


def content_hash(value: Any) -> str:
    return hashlib.sha256(strict_json(value).encode("utf-8")).hexdigest()


def _clean_text(value: str | None, limit: int) -> str:
    text = html.unescape(_TAG_RE.sub(" ", value or ""))
    text = _SPACE_RE.sub(" ", text).strip()
    return text[:limit]


def _host_is_public(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        if host.lower() == "localhost" or host.lower().endswith(".local"):
            return False
        try:
            addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        except socket.gaierror as exc:
            raise NewsError("feed hostname could not be resolved safely") from exc
        return bool(addresses) and all(_host_is_public(item) for item in addresses)
    return bool(address.is_global)


def validate_source_url(url: str, allowed_hosts: Sequence[str], *, resolve_host: bool = False) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise NewsError("feed URL must use HTTPS with a hostname")
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise NewsError("feed URL credentials and non-HTTPS ports are forbidden")
    secret_names = {"key", "api_key", "apikey", "token", "access_token", "auth",
                    "authorization", "password", "signature", "sig"}
    if any(name.lower() in secret_names for name, _ in urllib.parse.parse_qsl(
            parsed.query, keep_blank_values=True)):
        raise NewsError("feed URL must not contain credentials or secret query parameters")
    allowed = {host.lower().rstrip(".") for host in allowed_hosts}
    host = parsed.hostname.lower().rstrip(".")
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None
    public = (_host_is_public(host) if resolve_host or literal is not None else
              host != "localhost" and not host.endswith(".local"))
    if host not in allowed or not public:
        raise NewsError("feed hostname is not explicitly allowlisted public HTTPS")
    return urllib.parse.urlunsplit(("https", parsed.netloc, parsed.path or "/",
                                   parsed.query, ""))


@dataclass(frozen=True)
class FeedSource:
    source_id: str
    publisher: str
    url: str
    allowed_hosts: tuple[str, ...]
    min_poll_seconds: int = 900
    max_calls_per_day: int = 48
    max_bytes: int = 1_000_000
    max_items: int = 50
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if (not isinstance(self.source_id, str) or not 0 < len(self.source_id) <= 100 or
                not isinstance(self.publisher, str) or not 0 < len(self.publisher) <= 200):
            raise NewsError("source identity and publisher are required")
        if (not isinstance(self.url, str) or len(self.url) > 2_000 or
                not isinstance(self.allowed_hosts, tuple) or not 1 <= len(self.allowed_hosts) <= 16 or
                not all(isinstance(host, str) and 0 < len(host) <= 253 for host in self.allowed_hosts)):
            raise NewsError("source URL/allowlist is invalid")
        validate_source_url(self.url, self.allowed_hosts)
        integers = (self.min_poll_seconds, self.max_calls_per_day, self.max_bytes, self.max_items)
        if any(isinstance(value, bool) or not isinstance(value, int) for value in integers):
            raise NewsError("source resource bounds must be integers")
        if (isinstance(self.timeout_seconds, bool) or not isinstance(self.timeout_seconds, (int, float)) or
                not math.isfinite(float(self.timeout_seconds))):
            raise NewsError("source timeout must be finite")
        if self.min_poll_seconds < 900 or not 1 <= self.max_calls_per_day <= 48:
            raise NewsError("source polling must be at least 15 minutes and at most 48 calls/day")
        if not 1 <= self.max_bytes <= 5_000_000 or not 1 <= self.max_items <= 100:
            raise NewsError("source byte/item bounds are invalid")
        if not 0 < self.timeout_seconds <= 30:
            raise NewsError("source timeout must be in (0, 30] seconds")


@dataclass(frozen=True)
class NewsDocument:
    evidence_id: str
    source_id: str
    source: str
    logical_id: str
    story_group: str
    version: int
    content_sha256: str
    url: str | None
    title: str
    summary: str
    published_at: str | None
    updated_at: str | None
    event_at: str | None
    first_received_at: str
    available_at: str
    supersedes: str | None = None
    retracted: bool = False


@dataclass(frozen=True)
class NewsAssessment:
    assessment_id: str
    as_of: str
    direction: str
    horizon: str
    uncertainty: str
    relevance: str
    entities: tuple[str, ...]
    sectors: tuple[str, ...]
    claims: tuple[Mapping[str, Any], ...]
    evidence_ids: tuple[str, ...]
    contradictory_evidence_ids: tuple[str, ...]
    stale: bool
    method: str = "bounded_context_v1"
    schema_version: int = SCHEMA_VERSION


def _child_text(node: ET.Element, names: Sequence[str]) -> str | None:
    wanted = {name.lower() for name in names}
    for child in list(node):
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag in wanted and child.text:
            return child.text.strip()
    return None


def _entry_link(node: ET.Element) -> str | None:
    direct = _child_text(node, ("link",))
    if direct and direct.startswith(("https://", "http://")):
        return direct
    for child in list(node):
        if child.tag.rsplit("}", 1)[-1].lower() == "link":
            href = child.attrib.get("href")
            if href and href.startswith(("https://", "http://")):
                return href
    return None


def _availability(first_received: str, published: str | None, updated: str | None) -> str:
    values = [datetime.fromisoformat(first_received.replace("Z", "+00:00"))]
    for value in (published, updated):
        if value:
            values.append(datetime.fromisoformat(value.replace("Z", "+00:00")))
    return iso_utc(max(values))


def parse_feed(data: bytes, source: FeedSource, first_received: datetime) -> list[dict[str, Any]]:
    """Parse bounded RSS/Atom headline and publisher-summary metadata."""

    if len(data) > source.max_bytes:
        raise NewsError("feed exceeds configured byte limit")
    lowered = data.lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise NewsError("feed DTD/entity declarations are forbidden")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise NewsError("feed XML is invalid") from exc
    root_kind = root.tag.rsplit("}", 1)[-1].lower()
    if root_kind not in {"rss", "feed", "rdf"}:
        raise NewsError("document is not a recognized RSS/Atom feed")
    received = iso_utc(first_received)
    entries = [node for node in root.iter()
               if node.tag.rsplit("}", 1)[-1].lower() in {"item", "entry", "deleted-entry"}]
    parsed: list[dict[str, Any]] = []
    for node in entries[:source.max_items]:
        kind = node.tag.rsplit("}", 1)[-1].lower()
        retracted = kind == "deleted-entry"
        title = _clean_text(_child_text(node, ("title",)), MAX_TITLE_CHARS)
        summary = _clean_text(_child_text(node, ("summary", "description", "content")),
                              MAX_SUMMARY_CHARS)
        published = parse_timestamp(_child_text(node, ("published", "pubdate", "date")))
        updated = parse_timestamp(_child_text(node, ("updated", "modified")))
        event_at = parse_timestamp(_child_text(node, ("event", "eventdate", "start")))
        url = _entry_link(node)
        supplied_id = (_child_text(node, ("guid", "id")) or
                       (node.attrib.get("ref") if retracted else None))
        if url and (len(url) > 2_000 or urllib.parse.urlsplit(url).scheme not in {"http", "https"}):
            url = None
        logical = supplied_id or url or content_hash({"source": source.source_id, "title": title})
        logical = str(logical)[:1_000]
        normalized_title = re.sub(r"[^a-z0-9 ]", "", title.lower())
        story_group = content_hash({"title": _SPACE_RE.sub(" ", normalized_title).strip()})
        body_hash = content_hash({"title": title, "summary": summary, "url": url,
                                  "published_at": published, "updated_at": updated,
                                  "event_at": event_at})
        parsed.append({"source_id": source.source_id, "source": source.publisher,
                       "logical_id": logical, "story_group": story_group,
                       "content_sha256": body_hash, "url": url, "title": title,
                       "summary": summary, "published_at": published,
                       "updated_at": updated, "event_at": event_at,
                       "first_received_at": received,
                       "available_at": _availability(received, published, updated),
                       "retracted": retracted})
    return parsed


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: Sequence[str]):
        self.allowed_hosts = tuple(allowed_hosts)

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        validate_source_url(newurl, self.allowed_hosts, resolve_host=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_feed_sync(source: FeedSource) -> tuple[bytes, datetime]:
    url = validate_source_url(source.url, source.allowed_hosts, resolve_host=True)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         _SafeRedirect(source.allowed_hosts))
    request = urllib.request.Request(url, headers={"User-Agent": "MNQ-Pilot-M7/1"})
    try:
        with opener.open(request, timeout=source.timeout_seconds) as response:
            final_url = response.geturl()
            validate_source_url(final_url, source.allowed_hosts, resolve_host=True)
            content = response.read(source.max_bytes + 1)
    except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
        raise NewsError("configured feed is unavailable") from exc
    if len(content) > source.max_bytes:
        raise NewsError("feed exceeds configured byte limit")
    return content, utc_now()


def _fetch_child(result_queue: multiprocessing.Queue, source: FeedSource) -> None:
    try:
        result_queue.put(("ok", _fetch_feed_sync(source)))
    except BaseException:
        result_queue.put(("error", None))


def fetch_feed(source: FeedSource) -> tuple[bytes, datetime]:
    """Fetch with a hard client wall deadline and no ambient proxy settings.

    DNS addresses are vetted before each initial/redirect request.  urllib does
    not pin that address through TLS, so a DNS rebinding race remains a documented
    limitation; private answers observed during validation are always refused.
    """

    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue(maxsize=1)
    process = context.Process(target=_fetch_child, args=(result_queue, source))
    process.start()
    try:
        status, result = result_queue.get(timeout=source.timeout_seconds)
    except queue.Empty as exc:
        if process.is_alive():
            process.terminate()
            process.join(5)
            if process.is_alive() and hasattr(process, "kill"):
                process.kill()
                process.join(5)
        raise NewsError("configured feed exceeded its wall deadline") from exc
    finally:
        if process.is_alive():
            process.join(1)
        if process.is_alive():
            process.terminate()
            process.join(5)
        result_queue.close()
        result_queue.join_thread()
        process.close()
    if status != "ok":
        raise NewsError("configured feed is unavailable")
    return result


def resolve_entities(title: str, summary: str,
                     entity_map: Mapping[str, Mapping[str, Sequence[str]]]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Resolve only exact configured aliases/tickers; ambiguous words are ignored."""

    text = f" {title} {summary} "
    upper_tokens = set(_TOKEN_RE.findall(text))
    lower = text.lower()
    entities: set[str] = set()
    sectors: set[str] = set()
    for entity, settings in entity_map.items():
        aliases = tuple(str(alias) for alias in settings.get("aliases", ()))
        tickers = tuple(str(ticker).upper() for ticker in settings.get("tickers", ()))
        alias_hit = any(re.search(rf"(?<!\w){re.escape(alias.lower())}(?!\w)", lower)
                        for alias in aliases if len(alias.strip()) >= 3)
        cashtags = {token.upper() for token in re.findall(r"\$([A-Za-z][A-Za-z0-9.]{0,7})", text)}
        allow_bare = bool(settings.get("allow_bare_ticker", False))
        ticker_hit = any(ticker in cashtags or (allow_bare and ticker in upper_tokens)
                         for ticker in tickers)
        if alias_hit or ticker_hit:
            entities.add(entity)
            sectors.update(str(item) for item in settings.get("sectors", ()))
    return tuple(sorted(entities)), tuple(sorted(sectors))


def validate_assessment(payload: Mapping[str, Any], known_documents: Mapping[str, Mapping[str, Any]],
                        *, as_of: datetime, entity_map: Mapping[str, Mapping[str, Sequence[str]]],
                        max_chars: int = 20_000, freshness_seconds: int = 86_400,
                        unavailable_sources: Sequence[str] = ()) -> NewsAssessment:
    """Strictly validate untrusted model output against available evidence."""

    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise NewsError("assessment cutoff must be timezone-aware")
    if len(strict_json(payload).encode("utf-8")) > max_chars:
        raise NewsError("assessment response exceeds configured limit")
    required = {"direction", "horizon", "uncertainty", "relevance", "entities", "sectors",
                "claims", "evidence_ids", "contradictory_evidence_ids", "stale"}
    if set(payload) != required:
        raise NewsError("assessment fields do not match the strict schema")
    if payload["direction"] not in DIRECTIONS or payload["horizon"] not in HORIZONS:
        raise NewsError("assessment direction or horizon is invalid")
    if payload["uncertainty"] not in UNCERTAINTIES or not isinstance(payload["stale"], bool):
        raise NewsError("assessment uncertainty or stale state is invalid")
    if not isinstance(payload["relevance"], str) or len(payload["relevance"]) > 2_000:
        raise NewsError("assessment relevance is invalid")
    allowed_entities = set(entity_map)
    allowed_sectors = {str(sector) for item in entity_map.values() for sector in item.get("sectors", ())}
    for key in ("entities", "sectors", "evidence_ids", "contradictory_evidence_ids", "claims"):
        if not isinstance(payload[key], list) or len(payload[key]) > 100:
            raise NewsError(f"assessment {key} must be a bounded list")
    if not all(isinstance(item, str) for item in (*payload["entities"], *payload["sectors"],
                                                  *payload["evidence_ids"],
                                                  *payload["contradictory_evidence_ids"])):
        raise NewsError("assessment identifiers must be strings")
    entities = tuple(payload["entities"])
    sectors = tuple(payload["sectors"])
    if any(item not in allowed_entities for item in entities) or any(item not in allowed_sectors for item in sectors):
        raise NewsError("assessment contains an unconfigured entity or sector")
    evidence = tuple(payload["evidence_ids"])
    contradictory = tuple(payload["contradictory_evidence_ids"])
    if len(set((*evidence, *contradictory))) != len(evidence) + len(contradictory):
        raise NewsError("assessment evidence identifiers must be unique")
    if payload["direction"] in {"bullish", "bearish", "mixed"} and not evidence:
        raise NewsError("directional assessment requires supporting evidence")
    cutoff = as_of.astimezone(timezone.utc)
    computed_stale = not evidence
    for evidence_id in (*evidence, *contradictory):
        document = known_documents.get(evidence_id)
        if document is None:
            raise NewsError("assessment cites unknown evidence")
        available = datetime.fromisoformat(str(document["available_at"]).replace("Z", "+00:00"))
        if available > cutoff:
            raise NewsError("assessment cites evidence unavailable at its cutoff")
        if document.get("retracted"):
            raise NewsError("assessment cannot cite retracted evidence as available")
        freshness_values = [document.get("first_received_at"), document.get("published_at"),
                            document.get("event_at")]
        known_times = [datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                       for value in freshness_values if value]
        if not known_times or any((cutoff - stamp.astimezone(timezone.utc)).total_seconds() > freshness_seconds
                                  for stamp in known_times):
            computed_stale = True
        if document.get("source_id") in set(unavailable_sources):
            computed_stale = True
    claims = tuple(payload["claims"])
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != {"kind", "text", "evidence_ids"}:
            raise NewsError("claim fields do not match the strict schema")
        if claim["kind"] not in CLAIM_KINDS or not isinstance(claim["text"], str) or len(claim["text"]) > 2_000:
            raise NewsError("claim type or text is invalid")
        if (not isinstance(claim["evidence_ids"], list) or not claim["evidence_ids"] or
                len(claim["evidence_ids"]) > 100 or
                not all(isinstance(item, str) for item in claim["evidence_ids"])):
            raise NewsError("claim requires a bounded nonempty evidence list")
        if any(item not in evidence and item not in contradictory for item in claim["evidence_ids"]):
            raise NewsError("claim cites evidence outside the assessment")
    if (computed_stale or not evidence) and payload["direction"] not in {"unknown", "neutral"}:
        raise NewsError("stale/unavailable evidence cannot support a directional assessment")
    normalized = {key: payload[key] for key in sorted(required)}
    assessment_id = content_hash({"as_of": iso_utc(as_of), "payload": normalized})
    return NewsAssessment(assessment_id=assessment_id, as_of=iso_utc(as_of),
                          direction=str(payload["direction"]), horizon=str(payload["horizon"]),
                          uncertainty=str(payload["uncertainty"]), relevance=payload["relevance"],
                          entities=entities, sectors=sectors, claims=claims,
                          evidence_ids=evidence, contradictory_evidence_ids=contradictory,
                          stale=computed_stale)


def assessment_dict(value: NewsAssessment) -> dict[str, Any]:
    return asdict(value)
