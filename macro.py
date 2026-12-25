"""The Fed's interest rate and the big US economy numbers, from the offices that publish them.

No keys. Each number is passed on as published, or worked out from two published
index values (yearly inflation, jobs added). A number that was never published
stays empty. A source that fails keeps its last real answer, with that answer's time.
"""
import asyncio
import csv
import io
import json
import re
import ssl
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import aiohttp
from lxml import html

from common import now_ms

EASTERN = ZoneInfo("America/New_York")
MAX_BYTES = 5_000_000
FRESH_MINUTES = 90      # BLS allows 25 questions a day without a key
LOOK_MINUTES = 20
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
NYFED = "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/500.json"
BLS = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BEA = "https://www.bea.gov/data/"
FOMC = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
CALENDAR = "https://www.newyorkfed.org/research/calendars/nationalecon_cal.html"
BEA_DATES = "https://apps.bea.gov/API/signup/release_dates.json"
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/all/{0}"
            "?type=daily_treasury_yield_curve&field_tdr_date_value_month={0}&_format=csv")


async def get(http, url, **post):
    async with (http.post(url, **post) if post else http.get(url)) as response:
        response.raise_for_status()
        raw = b""
        while len(raw) <= MAX_BYTES and (more := await response.content.read(MAX_BYTES)):
            raw += more
    if len(raw) > MAX_BYTES:
        raise ValueError("the answer was too large")
    return raw.decode("utf-8-sig")


def text(markup):
    return " ".join(html.fromstring(markup).text_content().split())


def item(id, name, value, period, before="", why="", link=""):
    return {"id": id, "name": name, "value": value, "period": period, "before": before, "why": why, "link": link}


# ---- numbers

async def rate(http):
    rows = json.loads(await get(http, NYFED))["refRates"]
    span = lambda r: f"{r['targetRateFrom']:.2f}% to {r['targetRateTo']:.2f}%"
    now = rows[0]
    changed = next(((new, old) for new, old in zip(rows, rows[1:]) if new["targetRateTo"] != old["targetRateTo"]), None)
    before = ""
    if changed:
        before = f"{'Raised' if changed[0]['targetRateTo'] > changed[1]['targetRateTo'] else 'Cut'} on {changed[0]['effectiveDate']}, was {span(changed[1])}"
    return {"items": [item("rate", "Fed interest rate", span(now), now["effectiveDate"], before,
                           "Higher rates usually weigh on stocks and coins, lower rates usually help.",
                           "https://www.newyorkfed.org/markets/reference-rates/effr")]}


def monthly(series):
    """{(year, month): value or None}, newest first. M13 is a yearly average."""
    found = {}
    for row in series["data"]:
        if re.fullmatch(r"M(0[1-9]|1[0-2])", row["period"]):
            try:
                found[(int(row["year"]), int(row["period"][1:]))] = float(row["value"])
            except ValueError:
                found[(int(row["year"]), int(row["period"][1:]))] = None  # "-": never published
    return dict(sorted(found.items(), reverse=True))


def earlier(key, months):
    n = key[0] * 12 + key[1] - 1 - months
    return n // 12, n % 12 + 1


async def bls(http):
    ids = {"CUUR0000SA0": "cpi", "CUUR0000SA0L1E": "core", "LNS14000000": "jobless", "CES0000000001": "jobs"}
    answer = json.loads(await get(http, BLS, json={"seriesid": list(ids)}))
    if answer.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError((answer.get("message") or ["no reason given"])[0][:120])
    data = {ids[s["seriesID"]]: monthly(s) for s in answer["Results"]["series"]}
    label = lambda k: f"{MONTHS[k[1] - 1]} {k[0]}"

    def yearly(series, key):
        now, then = series.get(key), series.get(earlier(key, 12))
        return f"{(now / then - 1) * 100:+.1f}%" if now and then else None

    def added(series, key):
        now, then = series.get(key), series.get(earlier(key, 1))
        return f"{(now - then) * 1000:+,.0f}" if now and then else None

    def show(series, key):
        return f"{series[key]:.1f}%" if series.get(key) is not None else None

    out = []
    for id, name, how, why, page in (
            ("cpi", "Inflation, CPI (1 year)", yearly, "Above the Fed's 2% goal makes rate cuts less likely.", "cpi"),
            ("core", "Core CPI, no food or energy", yearly, "The steadier part of inflation. The Fed watches it closely.", "cpi"),
            ("jobless", "Unemployment", show, "A rising number points to a weaker economy.", "empsit"),
            ("jobs", "Jobs added in the month", added, "Strong hiring can keep rates high, weak hiring can bring cuts.", "empsit")):
        series = data[id]
        if not series:
            raise ValueError(f"no numbers for {name}")
        key = next(iter(series))
        last = earlier(key, 1)
        out.append(item(id, name, how(series, key) or "not published", label(key),
                        f"{label(last)}: {how(series, last) or 'cannot be worked out, a month was never published'}", why,
                        f"https://www.bls.gov/news.release/{page}.nr0.htm"))
    return {"items": out}


async def bea(http):
    pages = (("pce", "PCE inflation (1 year)", "personal-consumption-expenditures-price-index", "The Fed's own 2% goal is measured with this one."),
             ("corepce", "Core PCE, no food or energy", "personal-consumption-expenditures-price-index-excluding-food-and-energy", "Often called the Fed's favorite inflation number."),
             ("gdp", "Economic growth, GDP (yearly pace)", "gdp/gross-domestic-product", "How fast the whole US economy grows after inflation."))
    bodies = await asyncio.gather(*(get(http, BEA + p[2]) for p in pages))
    out = []
    for (id, name, path, why), body in zip(pages, bodies):
        page = text(body)
        when = r"(Q[1-4] 20\d\d)(?: \([^)]*\))?" if id == "gdp" else rf"((?:{'|'.join(MONTHS)}) 20\d\d)"
        # Two periods straight after each other: that is the table at the top of the page.
        m = re.search(rf"{when} ?([+-]?\d+\.\d) ?% {when} ?([+-]?\d+\.\d) ?%", page.replace("\u2212", "-"))
        if not m:
            raise ValueError(f"the page for {name} has changed")
        out.append(item(id, name, f"{float(m[2]):+.1f}%", m[1], f"{m[3]}: {float(m[4]):+.1f}%", why, BEA + path))
    return {"items": out}


async def treasury(http):
    today = datetime.now(EASTERN)
    month, last = f"{today:%Y%m}", "{}{:02d}".format(*earlier((today.year, today.month), 1))
    rows = []
    for m in (month, last):  # early in a month there are no days yet
        try:
            rows += list(csv.DictReader(io.StringIO(await get(http, TREASURY.format(m)))))
        except aiohttp.ClientResponseError as exc:
            if exc.status != 404:
                raise
        if len(rows) >= 2:
            break
    if len(rows) < 2:
        raise ValueError("no yields were returned")
    day = lambda r: datetime.strptime(r["Date"], "%m/%d/%Y").strftime("%Y-%m-%d")
    rows.sort(key=day, reverse=True)
    return {"items": [item("ten", "US 10-year bond yield", f"{float(rows[0]['10 Yr']):.2f}%", day(rows[0]), f"{day(rows[1])}: {float(rows[1]['10 Yr']):.2f}%",
                           "Sets the price of borrowing. A fast rise often hurts tech stocks.",
                           "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve")]}


# ---- what comes next

def event(id, name, at, link, date_only=False):
    return {"id": id, "name": name, "time": int(at.timestamp() * 1000), "dateOnly": date_only, "link": link}


async def meetings(http):
    page = html.fromstring(await get(http, FOMC))
    found = []
    for box in page.xpath('//div[contains(@class,"panel-default")]'):
        year = re.search(r"(20\d\d) FOMC Meetings", " ".join(box.text_content().split()))
        if not year:
            continue
        for row in box.xpath('.//div[contains(@class,"fomc-meeting__month")]'):
            days = row.xpath('following-sibling::div[contains(@class,"fomc-meeting__date")]')
            m = re.fullmatch(r"(\d+)-(\d+)\*?", days[0].text_content().strip()) if days else None
            if not m:
                continue  # votes held without a meeting
            name = row.text_content().strip().split("/")[-1][:3]
            month = next(i for i, full in enumerate(MONTHS, 1) if full.startswith(name))
            found.append(event("fomc", "Fed rate decision", datetime(int(year[1]), month, int(m[2]), tzinfo=timezone.utc), FOMC, True))
    if not found:
        raise ValueError("no meetings were found")
    return {"next": found}


async def calendar(http):
    wanted = {"Consumer Price Index": ("cpi", "Inflation report (CPI)"), "Employment Situation": ("jobs", "Jobs report")}

    def read(body):
        page = html.fromstring(body)
        month = re.search(rf"({'|'.join(MONTHS)}) (20\d\d)", " ".join(e.text_content() for e in page.xpath('//td[contains(@class,"ts-data-table-head")]')))
        if not month:
            raise ValueError("the calendar page has changed")
        out = []
        for link in page.xpath('//span[contains(@class,"ts-accordion-content")]/a'):
            hit = wanted.get(" ".join(link.text_content().split()))
            day = re.match(r"\s*(\d+)", link.getparent().getparent().text or "")
            after = ""  # what stands between this link and the next one
            for e in link.itersiblings():
                if e.tag == "a":
                    break
                after += e.tail or ""
            clock = re.match(r"\s*\((\d\d):(\d\d)\)", after)
            if hit and day and clock:
                at = datetime(int(month[2]), MONTHS.index(month[1]) + 1, int(day[1]), int(clock[1]), int(clock[2]), tzinfo=EASTERN)
                out.append(event(*hit, at, CALENDAR))
        return out, page.xpath('string(//a[contains(.,"NEXT MONTH")]/@href)')

    found, more = read(await get(http, CALENDAR))
    if re.fullmatch(r"/research/calendars/[\w-]+\.html", more):
        found += read(await get(http, "https://www.newyorkfed.org" + more))[0]
    return {"next": found}  # may be empty: the calendar fills in a few weeks ahead


async def bea_dates(http):
    data = json.loads(await get(http, BEA_DATES))
    found = []
    for id, name, key in (("pce", "PCE inflation report", "Personal Income and Outlays"), ("gdp", "Growth report (GDP)", "Gross Domestic Product")):
        found += [event(id, name, datetime.fromisoformat(d), "https://www.bea.gov/news/schedule") for d in data[key]["release_dates"]]
    return {"next": found}


SOURCES = [("nyfed", "New York Fed", rate), ("bls", "Bureau of Labor Statistics", bls), ("bea", "Bureau of Economic Analysis", bea),
           ("tsy", "US Treasury", treasury), ("fedcal", "Fed meeting calendar", meetings), ("nycal", "NY Fed release calendar", calendar),
           ("beacal", "BEA release calendar", bea_dates)]


async def load(old=None):
    """old: what was shown before. What is still fresh is kept, so the offices are not asked too often."""
    old = {p["id"]: p for p in (old or {}).get("parts", [])}

    async def part(http, id, name, read):
        had = old.get(id)
        if had and had["ok"] and now_ms() - had["checked"] < FRESH_MINUTES * 60e3:
            return had
        try:
            return {"id": id, "name": name, "ok": True, "checked": now_ms(), **await read(http)}
        except Exception as exc:
            reason = "it took too long" if isinstance(exc, asyncio.TimeoutError) else f"error {exc.status}" if isinstance(exc, aiohttp.ClientResponseError) else str(exc)[:120] or type(exc).__name__
            return {**(had or {"id": id, "name": name, "checked": None}), "ok": False, "error": reason}

    connector = aiohttp.TCPConnector(ssl=ssl.create_default_context())
    async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=25), headers={"User-Agent": "market-terminal/0.1"}) as http:
        return {"parts": list(await asyncio.gather(*(part(http, *s) for s in SOURCES)))}


class Feed:
    """For the terminal: looks again every LOOK_MINUTES; load() keeps what is still fresh."""
    def __init__(self):
        self.lock, self.value, self.due = asyncio.Lock(), None, 0.0

    async def get(self):
        async with self.lock:
            if time.time() >= self.due:
                self.value = await load(self.value)
                self.due = time.time() + 60 * LOOK_MINUTES
            return self.value


feed = Feed()
