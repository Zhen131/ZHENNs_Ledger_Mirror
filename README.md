# Zhenn's Ledger Mirror

> 中文版见 [`README.zh.md`](README.zh.md)（开发期文档）。This English file is the main one.

What you said, what you did, what happened next. The reason for each trade sits beside the price 7, 30 and 90 days later.

![Mirror page](docs/img/ui_mirror.png)

*The Mirror page on the sample in `samples/`. The trades and the sentences are made up. The prices 7, 30 and 90 days later are real public market prices.*

A mirror for a personal trading ledger. It reads the backup exported by [ZHENNs_Ledger](https://github.com/Zhen131/ZHENNs_Ledger) and, for every trade, puts three things side by side:

- **what you said** — the sentence you wrote when you placed the order,
- **what you did** — the trade itself,
- **what happened next** — the price 7, 30 and 90 days later.

Then it stays quiet. The program never says "buy" or "sell", never predicts, never scores your wallet. It scores decisions, one at a time, at fixed horizons, and shows you the pattern. Every summary ends with the same sentence: *This is a summary of your own past records, not investment advice.*

Everything runs on your own machine. The language model runs through [Ollama](https://ollama.com); the only network access is a one-time download of public hourly candles, cached as CSV. Nothing from the ledger leaves the computer, and the demo pages listen on `localhost` only.

## What it does

| Layer | Name | What it produces | Language model? |
| --- | --- | --- | --- |
| 1 | **Mirror** | One row per trade: your sentence broken into eight fields, the trade, the outcome at 7 / 30 / 90 days | Once, to break sentences into fields |
| 2 | **Check-up** | Six behavioural indicators computed from trades and candles alone, each with its sample size and its source in the literature: disposition effect, monthly turnover, chasing, adding after a loss, rank effect, repurchase | No |
| 3 | **Look before you leap** | Type what you are thinking now. It is broken into the same fields, matched against your past sentences, and the outcomes of those moments are counted. One paragraph states the facts | Yes |

The three layers are also three pages of a small web app that looks like the ledger itself (see [Demo pages](docs/guide.md#demo-pages)).

## Quick start

Requirements: macOS on Apple Silicon (tested on 16 GB), Python 3.12, and Ollama with a 7–8B model for the two commands that read text (`ollama pull qwen2.5:7b`).

Keep the virtual environment **outside** iCloud Drive: iCloud marks files inside it as hidden, and Python 3.12 refuses to read a hidden `.pth` file, which breaks the editable install.

```bash
python3.12 -m venv ~/.venvs/zhenn-ledger-mirror
source ~/.venvs/zhenn-ledger-mirror/bin/activate
pip install -e ".[dev,ui]"
pytest                                             # offline: no network, no model, no Streamlit
```

Try it on the fictional sample that ships with the repository (51 trades, 4 assets, 39 made-up sentences in Chinese and English; 4 more trades have only the note 定投, "regular buy", so the picture above counts 43 with words):

```bash
ledger-mirror candles  samples/sample_backup.json   # one-time download of hourly candles into data/
ledger-mirror checkup  samples/sample_backup.json   # the six indicators
ledger-mirror --offline ui samples/sample_backup.json   # the three pages in your browser
```

## Try it on the simulated ledger

Two simulated ledgers ship in `docs/simulated-ledgers/`. **They are generated, not exported: every trade and every sentence in them is simulated.** They follow the overall habits of the author's own trading (which coins, how often, at what time of day, how large relative to a typical trade), never any single real trade, so the mirror can be shown at work without publishing anyone's real data. Opening deposit 10,000 USDT; 1,314 trades and 1,665 diary entries (thoughts written without an order), 2024-12-25 to 2026-09-22; every price lies inside the real hourly candle of its moment.

```bash
S=~/ledger-mirror-simulated   # any directory outside this repository, for the downloaded candles
ledger-mirror --data-dir $S candles docs/simulated-ledgers/habits/simulated-ledger-backup-v3.json   # one-time download of public hourly candles
ledger-mirror --data-dir $S crowd                    # optional: the Fear & Greed Index, one request
ollama pull qwen2.5:7b                               # page 3 reads your sentence with it
ledger-mirror --data-dir $S --offline ui --demo-dir docs/simulated-ledgers/habits
ledger-mirror --data-dir $S --offline ui --demo-dir docs/simulated-ledgers/control --port 8502   # the control book, side by side
```

Both books share their trades, so one download serves both. The candles go outside the repository on purpose: the guard refuses to write anything computed from a file named like a ledger backup into the repository. The backup file also imports into the ledger app (it passes the ledger's own import validation); import it into a new, empty ledger, because an import replaces the ledger it lands in.

What is in the two books, and sentences to try on page 3: [the guide](docs/guide.md#try-it-on-the-simulated-ledger).

## Data boundary

- A real export never enters this repository, not even its directory; `data/` is git-ignored and holds only public candles and what the fictional sample produces.
- Every test, every screenshot and every example in this file uses the fictional sample in `samples/`.
- *k* is never written anywhere; the demo ledger lives only in a private directory.
- The two simulated ledgers in `docs/simulated-ledgers/` are generated from aggregate habits (shares and distributions, never a single trade) and are public on purpose; the habit summary they were generated from stays private.
- This project never modifies the ledger's code; it only reads the file the ledger exports.
- Reports about real data carry ratios, counts and days, never quantities or amounts.

## Status

Development is paused. The code has not changed since September 2026.

Pre-alpha, built in September 2026 for the DEIK.AI Challenge 2026 demo round at the University of Debrecen, and reused for the *Introduction to NLP* course project. [Limitations](docs/guide.md#status-and-limitations).

## Documents

- [`docs/guide.md`](docs/guide.md): using your own ledger, the demo ledger and pages, the language model, what the numbers mean, the repository layout and all commands.
- [`docs/design.md`](docs/design.md): design notes.

## Credits

The K-line chart on page 3 is drawn with [TradingView Lightweight Charts™](https://www.tradingview.com/) (Apache-2.0); the library file, its licence and notice are kept in `src/ledger_mirror/ui/static/lightweight-charts/`, and the page loads nothing from the network.
