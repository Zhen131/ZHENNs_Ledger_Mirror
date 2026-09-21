# ZHENN Ledger Mirror

> 中文版见 [`README.zh.md`](README.zh.md). This English file is the main one.

A local-only mirror for a personal trading ledger. It reads the plaintext backup exported by [ZHENNs_Ledger](https://github.com/Zhen131/ZHENNs_Ledger), lines up three things for every trade — **what you said** (the free-text note written at order time), **what you did** (the trade itself) and **what happened next** (the price 7, 30 and 90 days later) — and shows the result without ever telling you what to do.

Everything runs on this machine. The language model runs through [Ollama](https://ollama.com); the only network access is a one-time download of public hourly candles, cached as CSV and never containing anything from the ledger. The demo pages listen on `localhost` only and send no usage statistics.

## What it does

| Layer | Name | What it produces | Needs a language model? |
| --- | --- | --- | --- |
| 1 | Mirror | Per trade: the note broken into fields, the trade, the N-day outcome | Yes, once, to break the notes into fields (`extract`) |
| 2 | Check-up | Six behavioural indicators from the trade table and hourly candles: disposition effect, monthly turnover, chasing, adding after a loss, rank effect, repurchase | No |
| 3 | Look before you leap | Type a thought now → find similar past moments → count what happened → a paragraph that states facts only | Yes |

The program never outputs "buy" or "sell". Every summary ends with a note that it is not investment advice. `docs/design.md` explains the agents, the feedback loop, the parameter choices and the definitions.

## Status (2026-09-21)

- Batch 01, the data foundation, and batch 02, the three-layer minimum (words, non-decision trades, the recall sheet, six indicators, the demo-ledger generator with a strict checker, fields v2, evaluation, mirror and look, `--offline`), are merged into `main`.
- Batch 03, the demo data: a masked demo ledger exists only in a private directory outside the repository; nothing of it is in Git.
- Batch 04, the demo pages (`ledger-mirror ui`), is on the branch `w17-04-demo-ui`, waiting for review.
- Built for the DEIK.AI Challenge 2026 demo round and the *Introduction to NLP* course project at the University of Debrecen.

## Data boundary

- **A real export never enters this repository**, not even its directory. It lives in a private directory on the machine, and every command is pointed at it with `--data-dir`.
- `data/` is git-ignored and holds only public candle caches and what the fictional sample produces.
- `samples/` holds a **fictional** backup (51 trades, 4 assets, 39 Chinese and English notes) with the exact shape of a real export. Every test and every screenshot uses it.
- The demo ledger is "real trades × one constant k that only its owner knows, plus the owner's own sentences": masking, not fabrication. All six indicators come out identical on the original and on the demo; `make-demo` checks that every time. k is never written anywhere.
- This project **never modifies the ledger's code**; it only reads the file the ledger exports.
- One safety rail: when the input file is named like a ledger export (`*-backup-*.json`), or a side file (notes, gold, excluded ids) lives outside the repository, and `--data-dir` or an output path falls inside the repository, the program refuses to run.

## Requirements and installation

- macOS on Apple Silicon (tested on a 16 GB machine), Python 3.12
- Ollama with a 7–8B model (default `qwen2.5:7b`: `ollama pull qwen2.5:7b`); only `extract` and `look` (and page 3 of the UI) need it

Keep the virtual environment **outside** iCloud Drive: iCloud marks files inside it as hidden, and Python 3.12 refuses to read a hidden `.pth` file, which breaks the editable install.

```bash
python3.12 -m venv ~/.venvs/zhenn-ledger-mirror
source ~/.venvs/zhenn-ledger-mirror/bin/activate
pip install -e ".[dev,ui]"
pytest
```

## Commands

All commands read one backup file and write only under `--data-dir` (default `data/`), a command's `--out`, and stdout. Global options: `--data-dir <dir>`, `--offline` (use the candle cache as it is, never fetch; moments past the cached end count as not due and the output says so).

```bash
ledger-mirror coverage      samples/sample_backup.json   # how many trades carry the trader's own words (counts and ratios) + non-decision counts
ledger-mirror candles       samples/sample_backup.json   # download and cache hourly candles
ledger-mirror outcomes      samples/sample_backup.json   # score every trade at 1/7/30/60/90/120 days
ledger-mirror disposition   samples/sample_backup.json   # disposition effect (Odean 1998)
ledger-mirror checkup       samples/sample_backup.json   # layer 2: the six indicators (A2 and A6 in both definitions), ratios and counts only; --json saves them
ledger-mirror strict-check  samples/sample_backup.json   # re-run the ledger's own import rules on a backup file

# recall sheet → three files (sentence sources, excluded ids, answer key); rerun after editing the sheet
ledger-mirror ingest-recall <sheet.md> --backup <export.json> --out <dir>

# the demo ledger: quantity, fee and total value × k, cash replaced by one opening deposit; then strict-check, read-back and the six-indicator equality run
ledger-mirror make-demo <export.json> --k <k> --cash 10000 --notes <notes_sources.json> --exclude <excluded_trade_ids.json> --gold <gold.json> --out <dir> [--show-max-k]

# the three below need Ollama running
ledger-mirror extract samples/sample_backup.json --gold samples/sample_note_labels.json --baseline   # break notes into fields and score against the key (the 39 fictional notes are a regression test)
ledger-mirror extract <export.json> --notes <notes_sources.json> --gold <gold.json> --baseline          # the real evaluation: every sentence in --notes
ledger-mirror mirror  samples/sample_backup.json [--notes …] [--exclude …]   # the mirror table (8 fields + a source column), grouped scores, two charts
ledger-mirror look    samples/sample_backup.json "市场莫名其妙地涨，看不懂，先不动。"   # similar moments (dates only under three) → fact sheet → one paragraph
```

`coverage`, `disposition`, `checkup`, `mirror`, `look` and `ui` accept `--exclude <excluded_trade_ids.json>`: those trades, like the non-decision trades the program recognises itself (exchange-task round trips, sales of airdropped coins), still move holdings and cash but are never samples.

With a real export, every file lives in a private directory and every output goes back there; k is typed on the command line only:

```bash
P=<private-dir>
ledger-mirror --data-dir $P coverage <export.json> --exclude $P/excluded_trade_ids.json
ledger-mirror --data-dir $P ingest-recall $P/<sheet>.md --backup <export.json> --out $P
ledger-mirror --data-dir $P --offline checkup <export.json> --exclude $P/excluded_trade_ids.json
ledger-mirror --data-dir $P make-demo <export.json> --k <k> --cash 10000 --notes $P/notes_sources.json --exclude $P/excluded_trade_ids.json --gold $P/gold.json --out $P/demo
```

## Demo UI

Three pages that look like the ledger itself (its palette, cards and sidebar), built with Streamlit. Install the `[ui]` extra (`pip install -e ".[dev,ui]"`), then:

```bash
ledger-mirror --offline ui samples/sample_backup.json                       # the fictional sample
ledger-mirror --data-dir $P --offline ui --demo-dir $P/demo                   # the demo ledger written by make-demo
```

`--demo-dir` infers the files by their standard names: the directory's only `*-backup-*.json`, `notes_sources_demo.json`, `excluded_trade_ids_demo.json` and `notes_fields.jsonl`; `--notes`, `--exclude` and `--fields` override the inference, and a missing file is reported in one line. The real-data guard applies as to every other command, so a demo directory outside the repository needs `--data-dir` outside it too. The server starts on `localhost` only (`--port`, default 8501), opens a browser tab (`--no-browser` to skip), and writes nothing.

| Page | What it shows | Model? |
| --- | --- | --- |
| Check-up | The counts, the six indicators as cards (reading, n, source, a dot for enough trades / small sample / not computable), and a Details card with monthly turnover, A6 in the liquidation definition and A1's four counts | No |
| Mirror | Every decision trade that carries your own words, one row each: date, asset, Buy/Sell, source, the sentence, the fields, the 7/30/90-day scores; a toggle for all eight fields; the valence × arousal chart | No |
| Look before you leap | Type a thought; it is broken into fields, matched against your records, and summarised in a paragraph that ends with the disclaimer. Nothing typed is saved | Yes — if Ollama is not running, this page says so and the other two work as usual |

The pages read what the command line computed (`compute_checkup`, `mirror_table`); no number is computed only for the screen, and no quantity, price or amount ever reaches a page. Screenshots on the fictional sample:

![Check-up](docs/img/ui_checkup.png)

![Mirror](docs/img/ui_mirror.png)

![Look before you leap](docs/img/ui_look.png)

## Repository layout

```
src/ledger_mirror/
  backup.py       read the backup JSON
  words.py        which note / rawText is the trader's own words (template sentences and JSON never are)
  coverage.py     how many trades carry words
  decisions.py    non-decision trades (task round trips, airdrop sales, no cost basis, excluded on the sheet): in holdings, never samples
  recall.py       recall sheet → notes_sources.json / excluded_trade_ids.json / gold.json
  prices.py       candle download and cache (Binance first, OKX fallback; --offline reads the cache only)
  outcomes.py     N-day scores
  holdings.py     holdings and average cost replayed from every trade
  disposition.py  disposition effect
  checkup.py      the six indicators A1–A6
  demo_ledger.py  the demo-ledger generator (× k, opening deposit, new ids, the trader's sentences)
  strict_check.py the ledger's import validation, re-implemented
  guard.py        real exports never point at a directory inside the repository
  schema.py       fields v2: definitions and vocabulary
  keywords.py     the two keyword fields: certainty, self_control
  agents/         extractor, checker, summarizer, baseline, the Ollama wrapper, the loop
  evaluate.py     scoring against the answer key (accuracy, wrong fields)
  mirror.py       the mirror table, source column, quadrant chart, timeline chart
  look.py         similar moments and the fact sheet (dates only under three)
  ui/             the demo pages: data.py (plain functions, tested), theme.py, components.py, charts.py, pages.py, app.py
  cli.py          command-line entry point
samples/          the fictional sample and its answer key (fields v2)
tests/            offline tests (no network, no model, no Streamlit)
docs/design.md    design notes; docs/img/ screenshots of the sample
```

## Definitions

- **The trader's own words**: text in `note` or `rawText` that is neither a template sentence (e.g. "完全成交现货", "按该委托的账单余额变动合并", "按委托合并", "Structured ledger entry", "替代原手工录入") nor JSON; when both columns qualify, `note` wins.
- **Non-decision trades**: a buy followed within 15 minutes by a sell of the same asset with quantity ≤ 1.1 × the buy (both marked); a sale of an asset never bought but received by airdrop, interest or gift; a sale with no cost basis; a trade marked "exclude" on the recall sheet. Holdings, average cost and cash still count them; no indicator, no mirror row, no match does.
- **Score**: the close of the hourly candle N days later against the execution price, positive for a buy that rose and a sell after which the price fell; fees are not deducted.
- **The six indicators** (trades and hourly candles only, never the notes; each with its n and its source):
  - A1 disposition effect PGR − PLR (Odean 1998); fewer than 10 sale days is flagged as a small sample.
  - A2 monthly turnover, two definitions: (buys + sells) ÷ month-end holdings value; (buys + sells) ÷ 2 ÷ month-start holdings value (Barber & Odean 2000).
  - A3 chasing: each buy's 24-hour move — the last completed hourly candle before the buy against the one 24 hours earlier — ranked within the asset's own distribution; share in the top 10% against a baseline of 10%, plus the 30-day mean score of those buys against the rest (Barber & Odean 2008).
  - A4 adding after a loss: the first buy within 7 days after a sale, as a share of the holdings value at that moment, after losing vs winning sales; a side with fewer than 5 is not shown (Coval & Shumway 2005).
  - A5 rank effect: with at least 3 positions held, whether the sold asset was the best or the worst; share against a baseline of 2 ÷ positions (Hartzmark 2015).
  - A6 repurchase: buying the same asset back within 90 days, after winning vs losing sales, in two definitions: any sale, and liquidations (Strahilevitz, Odean & Barber 2011).
- **The demo ledger**: every trade kept; `quantity`, `fee`, `totalValue` and transfer quantities multiplied by k; prices, times and asset names untouched; cash replaced by one deposit dated the day before the first trade; `rawText` removed everywhere, `note` kept only where it holds the trader's own sentence.
