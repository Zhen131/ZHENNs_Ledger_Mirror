# Zhenn's Ledger Mirror

> 中文版见 [`README.zh.md`](README.zh.md)（开发期文档）。This English file is the main one.

A mirror for a personal trading ledger. It reads the backup exported by [ZHENNs_Ledger](https://github.com/Zhen131/ZHENNs_Ledger) and, for every trade, puts three things side by side:

- **what you said** — the sentence you wrote when you placed the order,
- **what you did** — the trade itself,
- **what happened next** — the price 7, 30 and 90 days later.

Then it stays quiet. The program never says "buy" or "sell", never predicts, never scores your wallet. It scores decisions, one at a time, at fixed horizons, and shows you the pattern. Every summary ends with the same sentence: *This is a summary of your own past records, not investment advice.*

Everything runs on your own machine. The language model runs through [Ollama](https://ollama.com); the only network access is a one-time download of public hourly candles, cached as CSV. Nothing from the ledger leaves the computer, and the demo pages listen on `localhost` only.

![Check-up page on the fictional sample](docs/img/ui_checkup.png)

## Why a mirror

A trading ledger records what you did. It cannot tell you whether you are becoming a better judge or a worse one, because the reasoning behind each trade is gone the moment the order fills. A mirror keeps that reasoning next to the outcome, so that the next time you feel the same way you can see what that feeling has cost or earned you before.

Two things follow from that. The words must be honest, and people are only honest in a notebook nobody else reads — hence local-only, encrypted at the source, no cloud. And the mirror must not judge, or you will stop writing in it — hence facts only, no advice.

## What it does

| Layer | Name | What it produces | Language model? |
| --- | --- | --- | --- |
| 1 | **Mirror** | One row per trade: your sentence broken into eight fields, the trade, the outcome at 7 / 30 / 90 days | Once, to break sentences into fields |
| 2 | **Check-up** | Six behavioural indicators computed from trades and candles alone, each with its sample size and its source in the literature: disposition effect, monthly turnover, chasing, adding after a loss, rank effect, repurchase | No |
| 3 | **Look before you leap** | Type what you are thinking now. It is broken into the same fields, matched against your past sentences, and the outcomes of those moments are counted. One paragraph states the facts | Yes |

The three layers are also three pages of a small web app that looks like the ledger itself (see [Demo pages](#demo-pages)).

## Quick start

Requirements: macOS on Apple Silicon (tested on 16 GB), Python 3.12, and Ollama with a 7–8B model for the two commands that read text (`ollama pull qwen2.5:7b`).

Keep the virtual environment **outside** iCloud Drive: iCloud marks files inside it as hidden, and Python 3.12 refuses to read a hidden `.pth` file, which breaks the editable install.

```bash
python3.12 -m venv ~/.venvs/zhenn-ledger-mirror
source ~/.venvs/zhenn-ledger-mirror/bin/activate
pip install -e ".[dev,ui]"
pytest                                             # offline: no network, no model, no Streamlit
```

Try it on the fictional sample that ships with the repository (51 trades, 4 assets, 39 made-up sentences in Chinese and English):

```bash
ledger-mirror candles  samples/sample_backup.json   # one-time download of hourly candles into data/
ledger-mirror checkup  samples/sample_backup.json   # the six indicators
ledger-mirror --offline ui samples/sample_backup.json   # the three pages in your browser
```

## Try it on the simulated ledger

Two simulated ledgers ship in `docs/simulated-ledgers/`. **They are generated, not exported: every trade and every sentence in them is simulated.** They follow the overall habits of the author's own trading (which coins, how often, at what time of day, how large relative to a typical trade), never any single real trade, so the mirror can be shown at work without publishing anyone's real data. Opening deposit 10,000 USDT; 1,314 trades and 1,665 diary entries (thoughts written without an order), 2024-12-25 to 2026-09-22; every price lies inside the real hourly candle of its moment.

| Book | What it is |
| --- | --- |
| `habits/` | Five habits were planted before the mirror saw anything: chasing a rally, panic selling and buying on an influencer's call were arranged to turn out worse than usual; calm buying on a dip, in planned steps, was arranged to turn out better; buying on a fixed plan was left alone. `answer_key.json` records the plan; the mirror never reads it |
| `control/` | The same 1,314 trades, prices and times, with the sentences dealt at random. There is nothing to find, so the mirror should find nothing |

Type the same sentence on both books. A chasing sentence lights *worse than your usual* on `habits` and *no clear difference from your usual* on `control` — the check that the mirror is not seeing patterns that are not there.

```bash
S=~/ledger-mirror-simulated   # any directory outside this repository, for the downloaded candles
ledger-mirror --data-dir $S candles docs/simulated-ledgers/habits/simulated-ledger-backup-v3.json   # one-time download of public hourly candles
ledger-mirror --data-dir $S crowd                    # optional: the Fear & Greed Index, one request
ollama pull qwen2.5:7b                               # page 3 reads your sentence with it
ledger-mirror --data-dir $S --offline ui --demo-dir docs/simulated-ledgers/habits
ledger-mirror --data-dir $S --offline ui --demo-dir docs/simulated-ledgers/control --port 8502   # the control book, side by side
```

Both books share their trades, so one download serves both. The candles go outside the repository on purpose: the guard refuses to write anything computed from a file named like a ledger backup into the repository. The backup file also imports into the ledger app (it passes the ledger's own import validation); import it into a new, empty ledger, because an import replaces the ledger it lands in.

Sentences to try on page 3 (checked on both books on 2026-09-24):

| Sentence | `habits` | `control` |
| --- | --- | --- |
| ETH jumped more than 10% in a day, my heart is racing, it feels like it will keep going, I couldn't help chasing it. | worse than your usual | no clear difference |
| ADA keeps falling, I'm panicking and scared, it will drop further, I'm selling everything now. | worse than your usual (sells) | no clear difference |
| BTC dropped quite a lot. I am calm and still bullish, so I am adding a small amount in batches, exactly as my plan says, expecting it to recover. | better than your usual | no clear difference |
| Today is my monthly BTC day, buying one portion as my DCA plan says, whatever the price does. | no clear difference | no clear difference |

The extractor reads Chinese more finely than English; in English, say how you feel, what you are doing and why (*excited*, *calm*, *panicking*; *buying*, *adding*, *selling*; *gut feeling*, *my plan*, *an influencer said*), or it may read only *positive* or *negative*. Page 3 lists the fields it read, so a misreading is visible. The same sentences in Chinese are in [`README.zh.md`](README.zh.md#在模拟账本上试一试).

## Using your own ledger

Export a plaintext backup from the ledger and keep it, together with everything computed from it, in a private directory outside this repository. Every command takes `--data-dir` to point there; a guard refuses to run if a file named like a real export would land inside the repository.

```bash
P=<private-dir>
E=<private-dir>/<your-export>.json

ledger-mirror --data-dir $P coverage $E              # how many trades carry your own words (counts only)
ledger-mirror --data-dir $P candles  $E              # hourly candles for every asset you traded
ledger-mirror --data-dir $P checkup  $E              # layer 2
ledger-mirror --data-dir $P extract  $E              # layer 1: break every sentence into fields (needs Ollama)
ledger-mirror --data-dir $P mirror   $E              # the mirror table and two charts
ledger-mirror --data-dir $P look     $E "the thought you have right now"   # layer 3
```

If your history has few sentences (most do — nobody writes on every trade), the recall sheet fills the gap: a Markdown table where you pick trades, look at what you could see at the time, and write what you were thinking. `ingest-recall` turns it into sentence sources (each tagged *recalled*, never mixed up with what you wrote at the time), an exclusion list, and an answer key for evaluating the model:

```bash
ledger-mirror --data-dir $P ingest-recall $P/recall.md --backup $E --out $P
ledger-mirror --data-dir $P extract $E --notes $P/notes_sources.json --gold $P/gold.json --baseline
```

## The demo ledger: masking, not fabrication

To show the mirror to other people without showing them your money, `make-demo` builds a second ledger from the real one: every quantity, fee and total value is multiplied by one constant *k*, cash is replaced by a single opening deposit, machine-generated notes are dropped, and only your own sentences are kept. Prices, times, assets and directions are untouched, so every ratio, every score and all six indicators come out **identical** on the original and on the demo — `make-demo` recomputes them on both and refuses to finish if they differ by more than one part in a million. *k* is typed on the command line and never written anywhere.

```bash
ledger-mirror --data-dir $P make-demo $E --k <k> --cash 10000 \
    --notes $P/notes_sources.json --exclude $P/excluded_trade_ids.json --gold $P/gold.json --out $P/demo
ledger-mirror --data-dir $P extract $P/demo/<demo>-backup-v3.json --notes $P/demo/notes_sources_demo.json --out $P/demo/notes_fields.jsonl
ledger-mirror --data-dir $P --offline ui --demo-dir $P/demo
```

The demo ledger passes the ledger's own import validation (`strict-check` re-implements it), so it is meant to be importable into the ledger app like any backup (the owner's final check is to import it once).

## Demo pages

`ledger-mirror ui` starts a Streamlit app with the ledger's own palette, cards and sidebar. It reads what the command line computed and computes nothing new for the screen; no quantity or amount ever reaches a page, and the only prices are page 3's (each similar moment's, so the chart can show where you were); nothing typed is saved.

| Page | What it shows | Model? |
| --- | --- | --- |
| **Check-up** | The counts, the six indicators as cards (reading, *n*, source, and a dot for *enough trades / small sample / not computable* — coloured by sample size, never by good or bad), and a Details card with turnover month by month | No |
| **Mirror** | Every decision trade that carries your own words, one row each: date, asset, Buy/Sell, source, the sentence, the fields, the 7 / 30 / 90-day scores; a toggle for all eight fields; the valence × arousal chart. With the crowd's cache (`ledger-mirror crowd`), two more cards: the Fear & Greed Index's five levels on the day of each buy and each sell — how many, how many due at 30 days, the share right, the mean score; counts only, no verdict | No |
| **Look before you leap** | Type a thought; it is broken into fields, matched against your records, and summarised in a paragraph that ends with the disclaimer. A K-line chart marks the similar moments on one asset's candles (▲ buy, ▼ sell, ● diary; green right, red wrong, grey not due), and the list under it names them — pick a row and the chart jumps to 30 days before and after that moment. With the crowd's cache, a tag by the main light gives the crowd's mood today (or on the cache's last day), the list gains a *Crowd that day* column and the chart a line under it; the mood is shown beside your records and never enters the fact sheet, the matching or the light | Yes — if Ollama is not running, this page says so and the other two work as usual |

The K-line chart on page 3 is drawn with [TradingView Lightweight Charts™](https://www.tradingview.com/) (Apache-2.0); the library file, its licence and notice are kept in `src/ledger_mirror/ui/static/lightweight-charts/`, and the page loads nothing from the network.

`--demo-dir` infers the files by their standard names (`*-backup-*.json`, `notes_sources_demo.json`, `excluded_trade_ids_demo.json`, `notes_fields.jsonl`); `--notes`, `--exclude` and `--fields` override it. `--model` picks the Ollama model for page 3; `--lang`, `--port` (default 8501), `--no-browser` and `--simulated` are the only other options. A backup whose name starts with `simulated-` (or `--simulated`) puts a *Simulated ledger* banner on top of all three pages.

### Language

The pages open in English. `ledger-mirror ui --lang zh-CN` opens them in Chinese, and the switch at the bottom of the sidebar (`English | 中文`) changes the language at any time. The choice lives in the URL (`?lang=zh-CN`), so it survives a page change, a refresh and a copied link, and is written to no file.

In Chinese, everything the program writes is Chinese: titles, cards, table heads, the field names and their values, the fact sheet, the paragraph on page 3 (the model is asked to write Chinese; the fallback template and the disclaimer are Chinese too). Four things are never translated: your own sentences, asset symbols, numbers and dates, and the references (`Odean 1998`). The English pages are byte-for-byte what they were before the switch existed (`tests/golden/`).

For contributors: a new language is one more table in `src/ledger_mirror/i18n.py` plus one entry in `LANGUAGES`; `pytest tests/test_i18n.py` lists every key that is still missing, every placeholder that differs, and every English sentence that would leak through.

![Check-up page in Chinese, on the fictional sample](docs/img/ui_checkup_zh.png)

![Mirror page](docs/img/ui_mirror.png)

![Look before you leap](docs/img/ui_look.png)

## How the language model is used

Three agents share one local model (`qwen2.5:7b`, temperature 0, fixed seed, 4k context), each with its own system instruction:

- the **extractor** breaks a sentence into six fields — valence, arousal, expectation, intent, reason, horizon — and must quote, character for character, the words that justify every field it fills;
- the **checker** reads the same sentence and rejects any field whose quote is not in it or does not support it; a rejected field goes back to the extractor, at most twice, and ends as *unstated* if it still cannot be justified;
- the **summarizer** sees only the fact sheet (counts, hit rates, mean scores, dates) and writes one paragraph; a guard scans it for advice words in both languages and falls back to a template if any appear.

Two more fields, certainty and self-control, are read by keyword lists, not by the model. A **baseline** — the same model, one prompt, no quotes, no checker — runs alongside for comparison. The design choice is that *saying nothing beats saying something wrong*: on the owner's own sentences the loop fills fewer fields than the baseline and gets fewer of them wrong (9 wrong fields against 27 on the same 57 answers). Parameters, prompts and definitions are in [`docs/design.md`](docs/design.md).

## What the numbers mean

- **Your own words**: text in `note` or `rawText` that is neither a template sentence from an import tool nor JSON; when both columns qualify, `note` wins.
- **Decision trades**: everything except a buy followed within 15 minutes by a sell of the same asset (an exchange task), a sale of an asset you never bought (airdrop, interest, gift), a sale with no cost basis, or a trade you excluded on the recall sheet. Non-decision trades still move holdings and cash; they are never samples.
- **Score**: the hourly close *N* days after the trade against the execution price — positive for a buy that rose and for a sell after which the price fell; fees are not deducted. Six horizons are computed (1 / 7 / 30 / 60 / 90 / 120 days), three are shown.
- **The six indicators** (trades and hourly candles only, never the sentences; each with its *n*):
  - **A1 disposition effect** — PGR − PLR, the share of gains realised minus the share of losses realised, on every sale day (Odean 1998). Fewer than 10 sale days is flagged as a small sample.
  - **A2 monthly turnover** — (buys + sells) ÷ 2 ÷ holdings value at the start of the month (Barber & Odean 2000); the month-end definition is also computed.
  - **A3 chasing** — each buy's 24-hour move, taken from the last completed hourly candle before the buy, ranked within that asset's own distribution; the share of buys in the top 10 % against a baseline of 10 %, and the 30-day mean score of those buys against the rest (Barber & Odean 2008).
  - **A4 adding after a loss** — the first buy within 7 days after a sale, as a share of holdings value, after losing versus winning sales; a side with fewer than 5 is not shown (Coval & Shumway 2005).
  - **A5 rank effect** — with at least three positions, whether the asset sold was the best or the worst performer; the share against a baseline of 2 ÷ positions (Hartzmark 2015).
  - **A6 repurchase** — buying the same asset back within 90 days, after winning versus losing sales (Strahilevitz, Odean & Barber 2011); computed for any sale and for liquidations.

## Data boundary

- A real export never enters this repository, not even its directory; `data/` is git-ignored and holds only public candles and what the fictional sample produces.
- Every test, every screenshot and every example in this file uses the fictional sample in `samples/`.
- *k* is never written anywhere; the demo ledger lives only in a private directory.
- The two simulated ledgers in `docs/simulated-ledgers/` are generated from aggregate habits (shares and distributions, never a single trade) and are public on purpose; the habit summary they were generated from stays private.
- This project never modifies the ledger's code; it only reads the file the ledger exports.
- Reports about real data carry ratios, counts and days, never quantities or amounts.

## Status and limitations

Pre-alpha, built in September 2026 for the DEIK.AI Challenge 2026 demo round at the University of Debrecen, and reused for the *Introduction to NLP* course project.

- The owner's own history has 463 trades over 22 months but only three sentences written at the time; the sentence layer starts the day you start writing. Seventeen recalled sentences, each tagged as recalled, fill the gap for the demo alongside the three written at the time.
- The extractor reads Chinese sentences more finely than English ones: on the simulated books an English sentence about calm buying on a dip was read as *positive* only and matched far more trades than its Chinese twin. Page 3 shows the fields it read, so a misreading is visible.
- Similar-moment matching is by field equality, not by meaning; fewer than three matches give dates only, never an average.
- Excess return over the market is not computed; scores are raw price moves.
- The model reads Chinese and English sentences; the interface is English or Chinese (the `--lang` option and the sidebar switch). Streamlit's own words (`Running…`, `Press ⌘+Enter to apply`) and the indicators' diagnostic notes (the hover text under each card, shared with the command line) stay English.

## Repository layout

```
src/ledger_mirror/
  backup.py        read the backup JSON
  words.py         which note / rawText is your own words
  coverage.py      how many trades carry words
  decisions.py     non-decision trades: in holdings, never samples
  recall.py        recall sheet → sentence sources, exclusions, answer key
  prices.py        candle download and cache (Binance first, OKX fallback; --offline reads the cache only)
  outcomes.py      N-day scores
  holdings.py      holdings and average cost replayed from every trade
  disposition.py   disposition effect
  checkup.py       the six indicators A1–A6
  demo_ledger.py   the demo-ledger generator (× k, opening deposit, new ids, your sentences)
  strict_check.py  the ledger's import validation, re-implemented
  guard.py         real exports never point at a directory inside the repository
  schema.py        the eight fields: definitions and vocabulary
  keywords.py      the two keyword fields: certainty, self_control
  agents/          extractor, checker, summarizer, baseline, the Ollama wrapper, the loop
  evaluate.py      scoring against the answer key (accuracy, wrong fields)
  mirror.py        the mirror table, grouped scores, the two charts
  look.py          similar moments and the fact sheet
  ui/              the demo pages: data.py (plain functions, tested), kline.py (the K-line arithmetic), state.py (page 3 between clicks),
                   theme.py, components.py, charts.py, chartlib.py + static/ (the vendored chart library), pages.py, app.py
  cli.py           command-line entry point
samples/           the fictional sample and its answer key; simulated/ the simulated-ledger generator
tests/             offline tests (no network, no model, no Streamlit)
docs/design.md     design notes; docs/img/ screenshots of the sample; docs/simulated-ledgers/ the two simulated ledgers
```

## All commands

Global options: `--data-dir <dir>` (default `data/`) and `--offline` (use the candle cache as it is; moments past its end count as not due).

| Command | What it does |
| --- | --- |
| `coverage <backup> [--exclude …]` | How many trades carry your words; non-decision counts |
| `candles <backup>` | Download and cache hourly candles |
| `outcomes <backup>` | Score every trade at six horizons |
| `disposition <backup> [--exclude …]` | Disposition effect (Odean 1998) |
| `checkup <backup> [--exclude …] [--json …]` | The six indicators |
| `strict-check <backup>` | Re-run the ledger's import rules on a backup file |
| `ingest-recall <sheet.md> --backup <export> --out <dir>` | Recall sheet → `notes_sources.json`, `excluded_trade_ids.json`, `gold.json` |
| `extract <backup> [--notes …] [--gold …] [--baseline] [--out …]` | Break sentences into fields with the local model; score against the key |
| `make-demo <export> --k <k> --cash <usdt> --out <dir> [...]` | Build the masked demo ledger and verify it |
| `mirror <backup> [--notes …] [--exclude …] [--fields …] [--charts-dir …]` | The mirror table, grouped scores, two charts |
| `look <backup> "<thought>" [...]` | Similar moments → fact sheet → one paragraph |
| `ui [backup] [--demo-dir …] [--lang en\|zh-CN] [--port …] [--no-browser]` | The three pages |
| `crowd` | The crowd's mood: fetch the [Crypto Fear & Greed Index](https://alternative.me/crypto/fear-and-greed-index/) (one request, nothing from the ledger in it) into `<data-dir>/crowd/fng_daily.csv` and print the last 7 days; with `--offline`, only read the cache. The pages read the cache and never go online |
