# Design notes

## The three layers

| Layer | Input | Arithmetic | Model |
| --- | --- | --- | --- |
| 1 Mirror | every trade with a note | fixed-horizon score at 1/7/30/60/90/120 days | extractor + checker turn the note into fields |
| 2 Check-up | the whole trade table | disposition effect (Odean 1998); silent vs noted trades | none |
| 3 Look before you leap | a thought typed now | match past trades on the stated fields; count what happened next | extractor + checker on the thought; summarizer on the fact sheet |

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
   up to three rounds. A field still rejected after the last round becomes
   `unstated`. The program prefers to say nothing over saying something wrong.

The **baseline** the course asks for is one prompt to the same model with the
same allowed values and no system instruction, no examples, no evidence, no
checker. Both are scored against the intended labels of the fictional sample.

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
  with a sale over all positions held at the start of that day.
