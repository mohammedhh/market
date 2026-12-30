# Market terminal

A free market dashboard for US stocks and crypto, with paper trading.

**Open it: https://mohammedhh.github.io/market/**

It holds no keys, asks for no wallet and cannot place real orders. If a source is down, the page says so and never fills the gap with made-up numbers. Public information only, not advice to buy or sell.

## Widgets: how each one works and where its data comes from

### Top bar

| Widget | How it works | Data source |
|---|---|---|
| **CMD** | Type a coin or a stock, with a candle size if you like (`ETH 15m`). It suggests matches while you type. A name is looked up as a coin first, then as a stock; put `$` in front to force a stock. Most other widgets then follow your pick. | Coins: [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only). Stocks: the SEC's company list and [Nasdaq's exchange list](https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs), both saved in this project |
| **US market status** | Shows open, pre-market, post-market, overnight or closed. Worked out from New York time, holidays and early closes. An emergency closing would not show. | [NYSE calendar](https://www.nyse.com/markets/hours-calendars), saved in this project |

### Main widgets

| Widget | How it works | Data source |
|---|---|---|
| **Main chart** | Opens on BTC with 15-minute candles. Coins update live. Stocks open in TradingView's own chart and may be delayed. | Coins: [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only). Stocks: [TradingView](https://www.tradingview.com/widget/) |
| **BUY, SELL OR CHILL?** | For a coin, it counts up to five signs: the change over the last 100 candles, the price against its 50-candle average, the 24-hour change (if the coin is on your watchlist), the buyers' share of the order book, and the buyers' share of the big trades (once there are ten). All signs weigh the same. One side must lead by 2, otherwise it says CHILL. For a stock, it shows TradingView's own gauge instead. | Coins: the widgets on this page (Binance). Stocks: [TradingView](https://www.tradingview.com/widget/) |
| **WATCHLIST** | STOCKS is a fixed list of ten. CRYPTO is your own list: add or remove coins, and it is remembered in your browser only. | Stocks: [TradingView](https://www.tradingview.com/widget/). Coins: [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only) |
| **MARKET SHAKERS** | Official news and Trump's public posts from the last 30 days, newest first. Keywords add a topic and tickers that might be affected; this is a guess, not a forecast. MARKET shows only tagged headlines, and the next tab shows only those about your pick. | [White House](https://www.whitehouse.gov/presidential-actions/), [US Trade Representative](https://ustr.gov), [Federal Reserve](https://www.federalreserve.gov/newsevents/pressreleases.htm), [Federal Register](https://www.federalregister.gov), and Truth Social posts read from the [trumpstruth.org](https://trumpstruth.org) copy |
| **FED CALENDAR and FED WATCH** | Two tabs in MARKET SHAKERS. FED WATCH shows the next date and time left for five events: the Fed rate decision, CPI, jobs, PCE and GDP. FED CALENDAR lists every coming date found. A date that is not published yet is shown as "no date yet". | [Federal Reserve](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm), [New York Fed](https://www.newyorkfed.org/research/calendars/nationalecon_cal.html), [Bureau of Economic Analysis](https://www.bea.gov/news/schedule) |
| **MARKET MODE** | Prices that follow the S&P 500, Nasdaq 100, Dow Jones and Russell 2000 almost around the clock. They are not the futures themselves. | FOREX.com prices through [TradingView](https://www.tradingview.com/widget/) |
| **PREDICTIONS** | Up to three open questions about your pick, newest first. Questions with a price come before those without one, and bets on the next minutes or hours appear only when there is nothing longer. The bar shows the current price of each answer. | [Polymarket US](https://polymarket.us) |
| **TODAY'S BIG MOVERS** | Up to 25 names, by most traded, winners or losers over the last 24 hours. Very quiet names are left out: at least 100,000 USDT traded for stocks and 1 million USDT for coins. Refreshed every minute. | [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only). The stock prices are Binance's copies of US stocks, not the exchange's own prices |
| **NEWS** | The latest stories about your pick, with links to its news on two more sites. | [TradingView](https://www.tradingview.com/widget/). Links only: [Yahoo Finance](https://finance.yahoo.com) and [Investing.com](https://www.investing.com) |

### More widgets

| Widget | How it works | Data source |
|---|---|---|
| **ORDER BOOK** | Adds up the money waiting to buy and to sell within 0.1%, 0.25% or 0.5% of the price, and says which side has more. Coins only. | [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only) |
| **WHALE TRADES** | Lists live trades above the size you choose (50,000 at the start) and adds up bought against sold. Coins only. | [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only) |
| **DEFI TVL** | One year of the money held in crypto apps, for the coin's own blockchain or for all of them. | [DefiLlama](https://defillama.com). How it is counted: [DefiLlama-Adapters on GitHub](https://github.com/DefiLlama/DefiLlama-Adapters) |
| **CRYPTO BUBBLES** | Bubbles that show how much each coin moved. Shown as it is; offers and ads inside are theirs. | [cryptobubbles.net](https://cryptobubbles.net/en) |
| **NASDAQ 100 HEATMAP** | Every company in the Nasdaq 100, grouped by sector. A bigger block is a more valuable company. The color shows the price change over 1 hour. Always the Nasdaq 100. Prices may be delayed. | [TradingView](https://www.tradingview.com/heatmap/stock/#%7B%22dataSource%22%3A%22NASDAQ100%22%2C%22blockColor%22%3A%22change%7C60%22%2C%22blockSize%22%3A%22market_cap_basic%22%2C%22grouping%22%3A%22sector%22%7D) |
| **SEC FILINGS** | Revenue, profit and profit per share against the same period a year earlier, plus the newest filings. It covers the tickers in [stocks.json](stocks.json). Funds have no company results. | [SEC EDGAR](https://www.sec.gov/edgar), read with [edgartools on GitHub](https://github.com/dgunning/edgartools) |

### Behind the PAPER ONLY button

| Widget | How it works | Data source |
|---|---|---|
| **PAPER TRADING** | You start with 10,000 pretend USDT. Each trade is filled against the live order book with a 0.1% fee, and your result is compared with just holding BTC. Your account is kept in your browser only. Coins only. | [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only) |
| **STRATEGY TESTER** | Replays one of three rules on past prices: two averages, buy the dip (RSI) or breakout. The rule sees only finished candles and trades at the next candle's opening price. Fees are counted, and the result is compared with just holding the coin. It runs in your browser. Coins only. | [Binance public data](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only) |

## How the data stays fresh

- **Live in your browser:** Binance, TradingView, Polymarket US, DefiLlama and Crypto Bubbles.
- **Collected by GitHub Actions, then saved with the page:** the job is set to run twice an hour, and GitHub can start it late. Each run reads the news again. Fed and economy dates are read again about every two hours, and SEC results about once a day.
- If one of these saved sources fails, its last real answer stays, marked with its time or as not answering.

## Files in this project

| File | What it does |
|---|---|
| `site.zip` | The page itself |
| `refresh.py` | Runs the collectors below |
| `news.py` | Reads and tags the MARKET SHAKERS news |
| `macro.py` | Reads the Fed and economy dates |
| `sec.py` | Reads the company results |
| `common.py` | Small helpers shared by the collectors |
| `stocks.json` | The tickers with saved SEC results |
| `requirements.txt` | The exact version of every package used |
| `.github/workflows/publish.yml` | The timer that refreshes and publishes the page |

Charts and tables are drawn with [Lightweight Charts](https://github.com/tradingview/lightweight-charts) and [Perspective](https://github.com/finos/perspective).

Made with love by BuHussain.exe with the support of Claude.
