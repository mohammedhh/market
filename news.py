"""Trump and administration news from public feeds.

Headlines and times are passed on exactly as published. The "might affect" tags
are this program's own keyword matches, and the page labels them as a guess.
"""
import asyncio
import json
import re
import ssl
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import aiohttp
from lxml import etree, html

from common import Cached, now_ms

REFRESH_SECONDS = 120
MAX_AGE_DAYS = 30
MAX_BYTES = 5_000_000
ACCOUNT = "https://truthsocial.com/@realDonaldTrump"

SOURCES = [
    {"id": "truth", "name": "Truth Social", "url": "https://trumpstruth.org/feed",
     "note": "Trump's own posts. Truth Social blocks programs, so they are read from the trumpstruth.org copy; links open the official account."},
    {"id": "wh", "name": "White House", "url": "https://www.whitehouse.gov/presidential-actions/feed/", "note": "Official"},
    {"id": "ustr", "name": "US Trade Rep", "url": "https://ustr.gov/rss.xml", "note": "Official"},
    {"id": "fed", "name": "Federal Reserve", "url": "https://www.federalreserve.gov/feeds/press_all.xml",
     "note": "Official. The Fed is independent of the administration."},
    {"id": "fr", "name": "Federal Register", "note": "Official legal text, date only",
     "url": "https://www.federalregister.gov/api/v1/documents.json?conditions[type][]=PRESDOCU&order=newest&per_page=20"},
    {"id": "cnbc", "name": "CNBC", "note": "News reporting",
     "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000113"},
]

# (what to look for, plain-language area, tickers). COIN: marks a crypto symbol.
RULES = [
    (r"tariffs?|import dut(?:y|ies)|trade (?:war|deal|truce|agreement)", "Trade", ["SPY"]),
    (r"china|chinese|beijing", "China trade", ["AAPL", "NVDA"]),
    (r"semiconductors?|chips?|export controls?", "Chips", ["NVDA", "AMD", "TSM"]),
    (r"artificial intelligence|\bAI\b|data cent(?:er|re)s?", "AI", ["NVDA", "MSFT"]),
    (r"steel|alumin(?:i)?um", "Metals", ["NUE", "AA"]),
    (r"coal", "Coal", ["BTU"]),
    (r"oil|gasoline|petroleum|opec|drilling|lng|natural gas", "Oil and gas", ["XOM", "CVX"]),
    (r"nuclear (?:energy|power|reactors?)|uranium", "Nuclear energy", ["CCJ"]),
    (r"automakers?|automobiles?|auto (?:industry|tariffs?)|electric vehicles?|\bEVs?\b", "Cars", ["GM", "F", "TSLA"]),
    (r"drug (?:prices?|pricing|makers?)|pharmaceuticals?|prescription drugs?|vaccines?", "Drug makers", ["PFE", "LLY"]),
    (r"medicare|medicaid|health insur(?:ance|ers?)|obamacare|affordable care act", "Health insurers", ["UNH"]),
    (r"crypto(?:currenc(?:y|ies))?|bitcoin|stablecoins?|digital assets?", "Crypto", ["COIN:BTC", "COIN"]),
    (r"interest rates?|rate cuts?|inflation|monetary policy|federal open market|fomc|powell|fed chair", "Interest rates", ["SPY", "TLT", "COIN:BTC"]),
    (r"banks?|banking|capital requirements?", "Banks", ["JPM", "BAC"]),
    (r"mortgages?|housing|homebuilders?|fannie mae|freddie mac", "Housing", ["LEN", "DHI"]),
    (r"farm(?:ers?|ing)?|agricultur(?:e|al)|soybeans?|\bbeef\b", "Farming", ["DE", "ADM"]),
    (r"defen[sc]e (?:spending|budget|contracts?|contractors?)|missiles?|department of war|pentagon", "Defense", ["LMT", "RTX"]),
    (r"offshoring|outsourcing", "Outsourcing", ["ACN", "IBM"]),
    (r"tax(?:es)? (?:cuts?|bill|credits?|increase)|corporate tax|government shutdown|debt ceiling", "Taxes and budget", ["SPY"]),
    (r"sanctions?|\brussia\b|\biran\b|ukraine|middle east", "World tension", ["XOM", "LMT"]),
    (r"nvidia", "Nvidia", ["NVDA"]), (r"\bapple\b", "Apple", ["AAPL"]), (r"tesla|elon musk", "Tesla", ["TSLA"]),
    (r"boeing", "Boeing", ["BA"]), (r"(?-i:Intel)(?! (?:[Aa]genc|[Cc]ommunit|[Oo]fficial|[Rr]eport|[Cc]hief|on ))", "Intel", ["INTC"]),
    (r"microsoft", "Microsoft", ["MSFT"]), (r"amazon", "Amazon", ["AMZN"]), (r"google|alphabet", "Google", ["GOOGL"]),
    (r"tiktok|oracle", "Oracle", ["ORCL"]), (r"facebook|instagram|\bmeta platforms\b", "Meta", ["META"]),
]
RULES = [(re.compile(rf"\b(?:{p})\b", re.I), area, tickers) for p, area, tickers in RULES]
ADMINISTRATION = re.compile(
    r"\btrump|white house|administration|treasury|bessent|lutnick|greer|vance|tariff|\bfed\b|federal reserve|"
    r"commerce department|supreme court|executive order|\bcongress|\bsenate|u\.s\.", re.I)


def tag(text):
    tags = []
    for pattern, area, tickers in RULES:
        if (m := pattern.search(text)):
            tags.append({"area": area, "word": m.group(0), "tickers": tickers})
    return tags


def plain(markup):
    if not markup or not markup.strip():
        return ""
    spaced = re.sub(r"(<br\s*/?>|</p>|</div>)", r" \1", markup)
    text = html.fromstring(f"<div>{spaced}</div>").text_content()
    return " ".join(re.sub(r"https?://\S+|View image", " ", text).split())


def safe_link(url):
    return url if url and url.startswith("https://") else None


def parse_rss(source, body):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=False)
    root = etree.fromstring(body, parser)
    if root is None:
        raise ValueError("the feed was not readable")
    items = []
    for node in root.iter("item"):
        # Some feeds add their own prefixed fields; look them up by plain name.
        field = {etree.QName(c).localname: (c.text or "").strip() for c in node if isinstance(c.tag, str)}
        title, body_text = plain(field.get("title")), plain(field.get("description"))
        try:
            when = parsedate_to_datetime(field["pubDate"])
        except (KeyError, ValueError):
            continue  # an item without a time cannot be shown honestly
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        link, flag = safe_link(field.get("link")), ""
        if source["id"] == "truth":
            original = field.get("originalUrl", "")
            if original.startswith(ACCOUNT + "/"):
                link = original
            title = body_text or title
            if field.get("removed") == "true":
                flag = "Deleted later"
        if source["id"] == "cnbc" and not ADMINISTRATION.search(f"{title} {body_text}"):
            continue
        if not title:
            continue
        # White House entries carry whole documents, so only titles are matched there.
        text = title if source["id"] in ("wh", "truth") else f"{title} {body_text}"
        items.append({"title": title[:600], "link": link, "time": int(when.timestamp() * 1000),
                      "dateOnly": False, "flag": flag, "tags": tag(text)})
    return items


def parse_register(body):
    items = []
    for doc in body.get("results", []):
        when = datetime.strptime(doc["publication_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        text = f"{doc['title']} {doc.get('abstract') or ''}"
        items.append({"title": doc["title"], "link": safe_link(doc.get("html_url")), "time": int(when.timestamp() * 1000),
                      "dateOnly": True, "flag": "", "tags": tag(text)})
    return items


async def read_source(http, source):
    """Fetch one feed. A failure is reported beside the source, not hidden."""
    status = {k: source[k] for k in ("id", "name", "note")}
    try:
        async with http.get(source["url"]) as response:
            response.raise_for_status()
            raw = await response.content.read(MAX_BYTES + 1)
            while len(raw) <= MAX_BYTES and (more := await response.content.read(MAX_BYTES + 1)):
                raw += more
            if len(raw) > MAX_BYTES:
                raise ValueError("the feed was too large")
        if source["id"] == "fr":
            items = parse_register(json.loads(raw))
        else:
            items = parse_rss(source, raw)
        if not items:
            raise ValueError("the feed had no usable items")
        for item in items:
            item["source"] = source["id"]
        return {**status, "ok": True, "checked": now_ms()}, items
    except Exception as exc:
        reason = "timed out" if isinstance(exc, asyncio.TimeoutError) else str(exc)[:120] or type(exc).__name__
        return {**status, "ok": False, "checked": now_ms(), "error": reason}, []


async def load():
    connector = aiohttp.TCPConnector(ssl=ssl.create_default_context())
    async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=20),
                                     headers={"User-Agent": "market-terminal/0.1"}) as http:
        results = await asyncio.gather(*(read_source(http, s) for s in SOURCES))
    oldest = (datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)).timestamp() * 1000
    items = [i for _, found in results for i in found if i["time"] >= oldest]
    items.sort(key=lambda i: i["time"], reverse=True)
    return {"account": ACCOUNT, "sources": [s for s, _ in results], "items": items[:150]}


feed = Cached(REFRESH_SECONDS, load, good=lambda r: all(s["ok"] for s in r["sources"]))
