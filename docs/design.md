# Design notes

## The three layers

| Layer | Input | Arithmetic | Model |
| --- | --- | --- | --- |
| 1 Mirror | every decision trade with the trader's own words (from the ledger or the recall sheet, each with a source) | fixed-horizon score at 1/7/30/60/90/120 days; valence × arousal quadrants | extractor + checker turn the words into six fields; two more come from keyword lists |
| 2 Check-up | the whole trade table and hourly candles | six indicators: disposition effect (Odean 1998), monthly turnover (Barber & Odean 2000), chasing (Barber & Odean 2008), adding after a loss (Coval & Shumway 2005), rank effect (Hartzmark 2015), repurchase (Strahilevitz, Odean & Barber 2011) | none |
| 3 Look before you leap | a thought typed now | match past trades on the stated fields; count what happened next; under three matches, dates only | extractor + checker on the thought; summarizer on the fact sheet |

Trades that were not decisions — an exchange-task round trip (buy and sell
of the same asset within 15 minutes), the sale of a coin that only ever
arrived as an airdrop, interest or gift, a sale with no cost basis, or a
trade the trader excluded on the recall sheet — still move holdings and
cash but are never samples: not in n, not in a numerator or denominator,
not in the mirror table, not a match.

## The fields (v2)

| field | values | read by |
| --- | --- | --- |
| valence | negative / neutral / positive / unstated | model |
| arousal | calm / activated / unstated | model |
| expectation | up / down / unsure / unstated | model |
| intent | buy / add / sell / reduce / hold / wait / unstated | model |
| reason | plan / news / technical / social / gut / cash_need / unstated | model |
| horizon | intraday / days / weeks / months / years / unstated | model |
| certainty | strong / weak / unstated | keyword lists (Loughran & McDonald 2011 modal words, Chinese and English) |
| self_control | restrained / gave_in / unstated | keyword lists (忍住 / 忍不住 / 没忍住 / 还是买了 …) |

The two keyword fields never enter the model's schema, the checker, or the
multi-agent-vs-baseline comparison; the matched keyword is written as their
evidence. Helpers: `assets_mentioned` (text match) and `summary_en` (one
English sentence for subtitles, never used in a computation).

## Why two agents and a loop

A 7–8B model asked to label a note in one pass over-fills: it states an
emotion the note never mentions, or quotes a label word as "evidence". The
pipeline therefore separates proposing from auditing:

1. **Extractor** (temperature 0): note → fields, with a verbatim quote for
   every field that is not `unstated`. It sees the note only.
2. **Exact layer** (code): every quote must occur in the note; a stated field
   without a quote is re-asked for one (a short second call); a field the
   model cannot quote is set back to `unstated`.
3. **Checker** (temperature 0): one yes/no question per stated field — does
   this quote, read plainly, justify this value under its definition?
4. Rejected fields go back to the extractor with the checker's reasons, for
   up to two rounds. A field still rejected after the last round becomes
   `unstated`. The program prefers to say nothing over saying something wrong.
5. **Keyword layer** (code): `certainty` and `self_control` are filled from
   keyword lists after the loop, for the pipeline and the baseline alike.

The **baseline** the course asks for is one prompt to the same model with the
same allowed values and no system instruction, no examples, no evidence, no
checker. Both are scored the same way: accuracy on the answer key, the
number of *wrong* fields (a stated value outside the allowed list — worse
than saying nothing), and seconds per sentence. The 39 fictional sample
notes are a regression test; the real answer key is the trader's own recall
sheet (`ingest-recall`), whose sentences are evaluated whether or not the
trade was a decision.

## The demo ledger

`make-demo` multiplies every quantity, fee and total value (and transfer
quantity) of the real export by one constant k, replaces the cash history
with a single opening deposit, swaps the ids, removes every machine-written
text and writes the trader's own sentences into `note`. Because all six
indicators are ratios of scaled quantities or use prices only, they come
out identical on the original and on the demo — `make-demo` computes both
and refuses to finish if any number differs by more than one part in a
million. `strict-check` re-implements the ledger's import validation so the
file is known to import before anyone tries. k is never written anywhere.

## The demo pages

`ledger-mirror ui` shows three Streamlit pages — Check-up, Mirror, Look
before you leap — that look like the ledger itself: its palette, cards and
sidebar are copied from the ledger's `globals.css`, nothing is invented.
The pages are read-only: `ui/data.py` loads the backup once and hands the
pages the same results the command line prints (`compute_checkup`,
`mirror_table`), so no number exists only on screen, and no column that
could carry a quantity, price or amount ever reaches a page (`mirror_rows`
asserts it). Only the third page computes anything, and only when asked:
the typed sentence goes through the extractor–checker loop, the fact sheet
and the summarizer exactly as `look` does, is never written to disk, and a
missing Ollama becomes a one-line notice rather than an error. The server
listens on `localhost` only, sends no usage statistics, and writes nothing.

## Parameters

- **Temperature 0** for extractor and checker: labelling must be
  reproducible; the same note must always give the same fields. **0.3** for
  the summarizer so the prose is not identical every time, with a
  temperature-0 retry if the guard finds advice words.
- **Context window 4096** is enough because no call ever sees more than one
  note. The summarizer gets a fact sheet of a dozen lines, never the notes
  or the trades, so context cannot leak into advice.
- **Seed fixed** so runs are repeatable.
- **Structured output**: Ollama's JSON-schema mode constrains the extractor to
  the field vocabulary; the checker and repair calls use tiny schemas.

## What the program will not do

- Say "buy" or "sell". The summarizer's system prompt forbids it, a regular
  expression rejects it, and the fallback is a template built from counts.
- Send anything from the ledger anywhere. Only asset symbols and time ranges
  go to the candle API, once, and the result is cached.
- Read the encrypted ledger file. It reads the plaintext backup the ledger
  exports, and only that.

## Definitions

- **Score** at N days: `(close at t+N − execution price) / execution price`,
  times +1 for a buy and −1 for a sell. Fees are not deducted.
- **Disposition effect**: `PGR − PLR` per Odean (1998), counted on every day
  with a decision sale over all positions held at the start of that day.
- **Monthly turnover**: two definitions are computed and both reported —
  the month's buy + sell value over the month-end holdings value, and
  (Barber & Odean 2000) the same volume halved over the month-start value.
  Trades are assigned to months by their local date; the month-end value
  is taken at the candle opening 23:00 UTC on the month's last day and the
  month-start value at the candle opening 00:00 UTC on its first day.
- **Gain or loss of a sale**: the sale price against the average cost of
  the position; a sale at exactly the average cost counts as a loss (A1,
  A4, A6).
- **Chasing**: a buy's 24-hour move ranked within the asset's own 24-hour
  moves over the whole candle cache; "chased" = top 10%, baseline 10%.
  Past 24 h = the 24 completed hourly candles before the hour of the buy:
  `close(t − 1 h) ÷ close(t − 25 h) − 1`, never the candle that contains
  the buy (it closes up to 59 minutes after it).
- **Repurchase**: within 90 days after a sale, in two definitions — after
  any sale, and after a liquidation (under 1% of the position left).
- **Small samples**: fewer than 10 sale days (A1), 30 buys (A3), 5 per side
  (A4), 10 sells (A5, A6) are flagged; under 3 similar moments the fact sheet
  gives dates only.
