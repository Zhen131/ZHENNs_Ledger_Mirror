# ZHENN Ledger Mirror

A local-only mirror for a personal trading ledger. It reads the plaintext backup exported by [ZHENNs_Ledger](https://github.com/Zhen131/ZHENNs_Ledger), lines up three things for every trade — **what you said** (the free-text note written at order time), **what you did** (the trade itself), and **what happened next** (the price 7, 30 and 90 days later) — and shows the result without ever telling you what to do.

Everything runs on this machine. Language models run through [Ollama](https://ollama.com); the only network access is a one-time download of public candle data, which is cached as CSV under `data/` and never contains anything from the ledger.

## What it does

| Layer | Name | What it produces | Needs a language model? |
| --- | --- | --- | --- |
| 1 | Mirror | Per trade: note → structured fields, the trade, the N-day outcome | Yes, for the note only |
| 2 | Check-up | Six behavioural indicators from the trade table and hourly candles: disposition effect, monthly turnover, chasing, adding after a loss, rank effect, repurchase | No |
| 3 | Look before you leap | Type a thought now → find similar past moments → show what happened → a summary that states facts only | Yes |

The program never outputs "buy" or "sell". Every summary ends with a note that it is not investment advice.

## Status

Pre-alpha. Built for the DEIK.AI Challenge 2026 demo round and the *Introduction to NLP* course project at the University of Debrecen. See `docs/` for the design notes.

## Data boundary

- `data/` is git-ignored. Real ledger exports, candle caches and any file derived from them live only there.
- `samples/` holds a **fictional** backup with the exact shape of a real export. All tests and development runs use it.
- The ledger repository itself is never modified by this project.

## Requirements

- macOS with Apple Silicon (tested on a 16 GB machine)
- Python 3.12
- Ollama with a 7–8B model (default: `qwen2.5:7b`)

Keep the virtual environment **outside** iCloud Drive. iCloud marks files inside it as hidden, and Python 3.12 refuses to read a hidden `.pth` file, which breaks the editable install.

```bash
python3.12 -m venv ~/.venvs/zhenn-ledger-mirror
source ~/.venvs/zhenn-ledger-mirror/bin/activate
pip install -e ".[dev]"
pytest
```

## Commands

All commands take a backup file and write only under `--data-dir` (default `data/`), a command's `--out`, and stdout. `--offline` uses the candle cache as it is and never fetches.

```bash
ledger-mirror coverage     samples/sample_backup.json   # how many trades carry the trader's own words; non-decision counts
ledger-mirror candles      samples/sample_backup.json   # download and cache hourly candles
ledger-mirror outcomes     samples/sample_backup.json   # score every trade at 1/7/30/60/90/120 days
ledger-mirror disposition  samples/sample_backup.json   # disposition effect, Odean (1998)
ledger-mirror checkup      samples/sample_backup.json   # layer 2: the six indicators, ratios and counts only
ledger-mirror strict-check samples/sample_backup.json   # re-run the ledger's own import rules on a backup
ledger-mirror ingest-recall <sheet.md> --backup <export.json> --out <dir>   # recall sheet → notes_sources / excluded ids / gold
ledger-mirror make-demo <export.json> --k <k> --cash 10000 --notes … --exclude … --gold … --out <dir>   # the masked demo ledger

# the ones below need Ollama running and a pulled model
ledger-mirror extract samples/sample_backup.json --gold samples/sample_note_labels.json --baseline
ledger-mirror mirror  samples/sample_backup.json     # layer 1: the table with a source column, grouped scores, two charts
ledger-mirror look    samples/sample_backup.json "市场莫名其妙地涨，看不懂，先不动。"
```

`docs/design.md` explains the agents, the feedback loop and the parameter choices.
