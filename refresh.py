"""Collects the news, the Fed and economy numbers and the SEC results for the public page. Runs on the free host.

A source that fails keeps its last real answer, with the time of that answer.
"""
import asyncio
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

import macro
import news
import sec

HERE = Path(__file__).parent
DATA = HERE / "site" / "data"
STOCKS = json.loads((HERE / "stocks.json").read_text(encoding="utf-8"))
PAGE = os.environ.get("PAGE_URL", "").rstrip("/")  # the page now online, to reuse what is still fresh
SEC_HOURS = 20
news.SOURCES = [s for s in news.SOURCES if s["id"] != "cnbc"]  # public records and public posts only


def previous(name):
    """What the page showed last: from the page online, else from the copy in this folder."""
    if PAGE.startswith("https://"):
        try:
            with urllib.request.urlopen(f"{PAGE}/data/{name}?t={int(time.time())}", timeout=20) as r:
                return json.loads(r.read())
        except Exception as exc:
            print(f"no online copy of {name}: {exc!r}"[:160])
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write(name, value):
    target = DATA / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


async def refresh_news():
    fresh, old = await news.load(), previous("news.json")
    down = {s["id"] for s in fresh["sources"] if not s["ok"]}
    if old and down:
        fresh["items"] = sorted([*fresh["items"], *(i for i in old["items"] if i["source"] in down)], key=lambda i: -i["time"])[:150]
    write("news.json", fresh)
    print("news:", len(fresh["items"]), "items, down:", sorted(down) or "none")


async def refresh_macro():
    fresh = await macro.load(await asyncio.to_thread(previous, "macro.json"))
    write("macro.json", fresh)
    print("Fed and economy:", " ".join(f"{p['id']}={'ok' if p['ok'] else p['error']}" for p in fresh["parts"]))


async def refresh_company(ticker):
    name = f"sec/{ticker}.json"
    old = await asyncio.to_thread(previous, name)
    if old and not old.get("error") and time.time() * 1000 - old["checked"] < SEC_HOURS * 3600e3:
        write(name, old)
        return "kept"
    new = await sec.report(ticker)
    if new.get("down") and old:
        write(name, old)
        return "failed, old one kept"
    write(name, new)
    return "failed" if new.get("down") else "no results" if new.get("error") else "read"


async def main():
    if not all(re.fullmatch(r"[A-Z]{1,6}", t) for t in STOCKS):
        sys.exit("stocks.json holds something that is not a ticker")
    results = await asyncio.gather(refresh_news(), refresh_macro(), *(refresh_company(t) for t in STOCKS))
    for word in sorted(set(results[2:])):
        print(f"SEC {word}:", " ".join(t for t, r in zip(STOCKS, results[2:]) if r == word))


asyncio.run(main())
