"""Company results from SEC filings through edgartools (no key).

Every number is one the company itself tagged in a filing. Nothing is computed
except the change between two of those numbers.
"""
import asyncio
import os
import re
import time
from datetime import date, timedelta

from common import HOME, now_ms

# These must be set before edgartools is imported.
os.environ["EDGAR_USE_SYSTEM_CERTS"] = "true"  # trust what Windows trusts (see common.py)
os.environ["EDGAR_LOCAL_DATA_DIR"] = str(HOME / "edgar")
os.environ["EDGAR_HTTP_TIMEOUT"] = "15"
os.environ.setdefault("EDGAR_IDENTITY", "market-terminal/0.1")  # a program name, no personal details
(HOME / "edgar").mkdir(parents=True, exist_ok=True)

try:
    import edgar  # noqa: E402
    from edgar.entity import CompanyNotFoundError  # noqa: E402
    BLOCKED = None
except ImportError as exc:  # Windows' Smart App Control can refuse a file edgartools needs. The rest must still start.
    edgar, BLOCKED = None, str(exc)
    print(f"SEC part is off: {BLOCKED}", flush=True)

SOURCE = f"SEC EDGAR via edgartools {edgar.__version__}" if edgar else "SEC EDGAR"
FORMS = ["10-K", "10-Q", "20-F", "40-F", "10-K/A", "10-Q/A", "20-F/A", "40-F/A"]
TTL = 30 * 60
TICKER = re.compile(r"[A-Z][A-Z0-9.\-]{0,9}")
QUARTER, YEAR = (80, 100), (350, 380)  # how many days each kind of period lasts

# Companies label the same thing differently. The first label that covers both
# this period and the one a year earlier is used, for both.
LINES = [
    ("Revenue", ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenuesNetOfInterestExpense",
                 "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet", "Revenue"]),
    ("Gross profit", ["GrossProfit"]),
    ("Operating profit", ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"]),
    ("Net profit", ["NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent", "ProfitLoss"]),
    ("Profit per share", ["EarningsPerShareDiluted", "DilutedEarningsLossPerShare", "EarningsPerShareBasicAndDiluted"]),
]
NAMES = {"10-K": "Annual report", "10-Q": "Quarterly report", "8-K": "Company news", "4": "Insider trade",
         "144": "Insider plans to sell", "DEF 14A": "Shareholder vote", "20-F": "Annual report (foreign)",
         "6-K": "Company news (foreign)", "SCHEDULE 13G": "Large holder", "SCHEDULE 13D": "Activist holder",
         "3": "New insider", "13F-HR": "Fund holdings"}
RESULTS = ["10-K", "10-Q", "20-F", "40-F"]


# ETFs the SEC's company list leaves out.
FUNDS = {'JEPQ': 'JPMorgan Nasdaq Equity Premium Income ETF', 'TLT': 'iShares 20+ Year Treasury Bond ETF'}


class NoResults(Exception):
    pass


def days(fact):
    return (fact.period_end - fact.period_start).days + 1


def collect(facts, concept, length):
    """{period end: newest filed fact} for one label and one kind of period."""
    found = {}
    for fact in facts.query().by_concept(concept, exact=True).execute():
        if fact.form_type not in FORMS or fact.numeric_value is None or not fact.period_start or not fact.period_end:
            continue
        if not length[0] <= days(fact) <= length[1]:
            continue
        key = (fact.period_end, fact.unit)
        if key not in found or fact.filing_date > found[key].filing_date:
            found[key] = fact
    return found


def year_before(found, end, unit):
    """The same period one year earlier. Fiscal years drift by a few days."""
    for (other, other_unit), fact in found.items():
        if other_unit == unit and timedelta(days=355) <= end - other <= timedelta(days=375):
            return fact
    return None


def block(facts, cik, length):
    tables = {c: collect(facts, c, length) for _, concepts in LINES for c in concepts}
    ends = [end for table in tables.values() for end, _ in table]
    if not ends:
        return None
    end = max(ends)
    rows, filing = [], None
    for label, concepts in LINES:
        best = None
        for concept in concepts:
            for (when, unit), now in tables[concept].items():
                if when != end:
                    continue
                before = year_before(tables[concept], end, unit)
                if best is None or (best[1] is None and before is not None):
                    best = (now, before)
        if best is None:
            rows.append({"label": label, "now": None})
            continue
        now, before = best
        filing = filing or now
        old = before.numeric_value if before else None
        rows.append({
            "label": label, "unit": now.unit, "now": now.numeric_value, "before": old,
            # A percentage from a loss or zero has no meaning, so none is given.
            "change": (now.numeric_value / old - 1) * 100 if old is not None and old > 0 else None,
            "beforeEnd": before.period_end.isoformat() if before else None,
        })
    return {"end": end.isoformat(), "start": filing.period_start.isoformat(), "rows": rows,
            "form": filing.form_type, "filed": filing.filing_date.isoformat(),
            "link": index_page(cik, filing.accession)}


def index_page(cik, accession):
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.html"


def _report(ticker):
    company = edgar.Company(ticker)
    # The newest filings only: some banks have hundreds of thousands.
    filings = company.get_filings(form=list(NAMES), trigger_full_load=False)
    newest = list(filings.head(8)) if filings is not None and len(filings) else []
    recent = [{"form": f.form, "name": NAMES.get(f.form.replace("/A", ""), ""), "filed": str(f.filing_date),
               "link": index_page(company.cik, f.accession_no)} for f in newest]
    facts = company.get_facts()
    blocks = [] if facts is None else [
        {"kind": kind, **b} for kind, length in (("QUARTER", QUARTER), ("FULL YEAR", YEAR))
        if (b := block(facts, company.cik, length))]
    if not blocks:
        raise NoResults(company.name)
    blocks.sort(key=lambda b: b["end"], reverse=True)
    results = company.get_filings(form=RESULTS, trigger_full_load=False)
    latest = list(results.head(3)) if results is not None and len(results) else []
    # Say so when a newer report exists whose numbers are not in the SEC's data yet.
    newer = next(({"form": f.form, "filed": str(f.filing_date), "link": index_page(company.cik, f.accession_no)}
                  for f in latest if str(f.period_of_report) > blocks[0]["end"]), None)
    age = (date.today() - date.fromisoformat(blocks[0]["end"])).days
    return {"ticker": ticker, "name": company.name, "blocks": blocks, "recent": recent, "newer": newer,
            "ageMonths": round(age / 30.4), "source": SOURCE, "checked": now_ms()}


def nothing(name):
    if re.search(r'\b(ETF|ETFS|FUND|FUNDS|TRUST)\b', name.upper()):
        return f'{name} has no company results at the SEC. Funds and ETFs do not report revenue or profit.'
    return f'The SEC data has no revenue or profit numbers for {name} yet. This can happen when a company listed recently.'


gate = asyncio.Semaphore(2)
kept = {}


async def report(text):
    ticker = text.strip().upper().lstrip("$").replace(".", "-")
    if not TICKER.fullmatch(ticker):
        return {"error": f"\"{text[:20]}\" does not look like a stock ticker.", "source": SOURCE}
    if ticker in FUNDS:
        return {'error': nothing(FUNDS[ticker]), 'source': SOURCE}
    if BLOCKED:
        why = "Windows blocks a file this panel needs" if "Application Control" in BLOCKED else "a program file this panel needs did not load"
        return {"error": f"SEC filings are off for now: {why}. The other panels are not affected.", "source": SOURCE}
    held = kept.get(ticker)
    if held and time.time() - held[0] < TTL:
        return held[1]
    async with gate:
        try:
            result = await asyncio.to_thread(_report, ticker)
        except CompanyNotFoundError:
            return {"error": f"{ticker} is not in this program's list of SEC companies. A company that listed recently can be missing.", "source": SOURCE}
        except NoResults as exc:
            return {'error': nothing(str(exc)), 'source': SOURCE}
        except Exception as exc:
            # edgartools opens the mutual fund list only after the company list had no match.
            if "company_tickers_mf" in str(exc):
                return {"error": f"{ticker} is not in this program's list of SEC companies. A company that listed recently can be missing.", "source": SOURCE}
            print(f"sec {ticker}: {exc!r}", flush=True)
            return {"error": f"Cannot read from the SEC ({type(exc).__name__}).", "down": True, "source": SOURCE,
                    "old": held[1] if held else None}
    kept[ticker] = (time.time(), result)
    return result
