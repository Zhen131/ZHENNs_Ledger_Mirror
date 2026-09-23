"""Step 4 of the simulated ledger: check what was written (51B §5, S-1 … S-10).

Two modes:

- ``bank``: S-6 on the sentence bank alone — how many sentences of each habit
  were read exactly as the habit's fingerprint, whether an ``other`` sentence
  was read as one, and whether the evidence survives filling in another coin,
  blogger and percentage. Prints the ids to rewrite.
- ``books``: S-1 … S-10 on the two books (S-10 calls the local model).

Every number is recomputed from the written files and the candles; the
generator's own bookkeeping is not trusted.

    python samples/simulated/selfcheck.py bank --bank $P/simulated/bank.json --fields $P/simulated/bank_fields.jsonl
    python samples/simulated/selfcheck.py books --dir $P/simulated --data-dir $P --real $P/30笔回忆清单.md \\
        --real $P/demo/notes_sources_demo.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import simlib as S  # noqa: E402
from ledger_mirror.agents.checker import quote_in_note  # noqa: E402
from ledger_mirror.backup import load_backup  # noqa: E402
from ledger_mirror.prices import HOUR_MS, CandleStore, to_ms  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
START = datetime(2024, 12, 25, tzinfo=timezone.utc)
END = datetime(2026, 9, 23, tzinfo=timezone.utc)
HABITS = ("H1", "H2", "H3", "H4", "H5")
TEST_VALUES = {"coin": "XRP", "blogger": "测试替换博主", "pct": "7%"}
FRESH_CHASE = "这波行情太猛了，今晚不进场就来不及了，肯定还会涨，我也冲进去"


def line(out: list[str], text: str = "") -> None:
    print(text, flush=True)
    out.append(text)


# ---------------------------------------------------------------- S-6 on the bank

def bank_report(bank: dict, fields: dict[str, dict], out: list[str]) -> dict:
    fingerprints = {h: S.five(fp) for h, fp in bank["fingerprints"].items()}
    per_habit = defaultdict(lambda: [0, 0])
    rewrite, other_hits, evidence_bad, missing = [], [], [], []
    for s in bank["sentences"]:
        record = fields.get(s["id"])
        if record is None or record["text"] != s["text"]:
            missing.append(s["id"])
            continue
        got = S.five(record["fields"])
        if s["habit"] in fingerprints:
            per_habit[s["habit"]][1] += 1
            if got == fingerprints[s["habit"]]:
                per_habit[s["habit"]][0] += 1
            else:
                rewrite.append((s["id"], s["habit"], "/".join(got), s["text"]))
        elif got in fingerprints.values():
            other_hits.append((s["id"], "/".join(got), s["text"]))
        values = {k: v for k, v in TEST_VALUES.items() if k in s["slots"]}
        if values:
            filled = S.fill_text(s, values)
            swapped = S.substitute_fields(s, record, values)
            problems = S.evidence_problems(filled, swapped["fields"])
            if problems:
                evidence_bad.append((s["id"], problems, s["text"]))
    line(out, "S-6 fingerprints (sentences read exactly as their habit's five fields):")
    ok = True
    for habit in HABITS:
        hit, total = per_habit[habit]
        rate = hit / total if total else 0.0
        ok &= rate >= 0.8
        line(out, f"  {habit} {'/'.join(fingerprints[habit])}: {hit}/{total} = {rate:.0%} {'PASS' if rate >= 0.8 else 'FAIL'} (line 80%)")
    line(out, f"  other sentences read as a fingerprint: {len(other_hits)} {'PASS' if not other_hits else 'FAIL'}")
    line(out, f"  evidence lost after filling test values: {len(evidence_bad)} {'PASS' if not evidence_bad else 'FAIL'}")
    line(out, f"  sentences without an up-to-date extraction: {len(missing)}")
    for sid, habit, got, text in rewrite:
        line(out, f"    rewrite {sid} ({habit}) got {got}: {text}")
    for sid, got, text in other_hits:
        line(out, f"    other-as-fingerprint {sid} got {got}: {text}")
    for sid, problems, text in evidence_bad:
        line(out, f"    evidence {sid} {problems}: {text}")
    return {"ok": ok and not other_hits and not evidence_bad and not missing, "rewrite": [r[0] for r in rewrite],
            "other": [o[0] for o in other_hits], "evidence": [e[0] for e in evidence_bad], "missing": missing}


# ---------------------------------------------------------------- books

def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


class Candles:
    def __init__(self, data_dir: Path, assets: list[str]) -> None:
        store = CandleStore(data_dir, offline=True)
        self.series = {}
        for asset in set(assets) | {"BTC"}:
            frame = store.load("binance", f"{asset}USDT").sort_values("open_time_ms")
            self.series[asset] = S.Series(asset, f"{asset}USDT", frame["open_time_ms"].to_numpy(), frame["high"].to_numpy(),
                                          frame["low"].to_numpy(), frame["close"].to_numpy())

    def moves(self, asset: str, moment: datetime) -> dict:
        ms = to_ms(moment)
        s = self.series[asset]
        return {"7d": s.change(ms, 168), "24h": s.change(ms, 24)}


def parse_at(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def load_book(folder: Path) -> dict:
    return {
        "backup_path": folder / "simulated-ledger-backup-v3.json",
        "raw": json.loads((folder / "simulated-ledger-backup-v3.json").read_text(encoding="utf-8")),
        "notes": read_jsonl(folder / "notes_fields.jsonl"),
        "journal": read_jsonl(folder / "journal.jsonl"),
        "journal_fields": read_jsonl(folder / "journal_fields.jsonl"),
        "key": json.loads((folder / "answer_key.json").read_text(encoding="utf-8")),
    }


def s1(books: dict, candles: Candles, out: list[str]) -> bool:
    line(out, "S-1 counts and times")
    ok = True
    for name, b in books.items():
        trades = b["raw"]["ledgerData"]["trades"]
        types = Counter(t["type"] for t in trades)
        moments = [parse_at(t["occurredAt"]) for t in trades] + [parse_at(j["at"]) for j in b["journal"]]
        inside = sum(START <= m < END for m in moments)
        worded = sum(bool(t.get("note")) for t in trades)
        zones = Counter(t["occurredTimeZone"] for t in trades)
        journal_zones = Counter(j["at"][-6:] for j in b["journal"])
        good = len(trades) == 1314 and types["buy"] == 876 and types["sell"] == 438 and len(b["journal"]) == 1665 and inside == len(moments)
        ok &= good
        line(out, f"  {name}: trades {len(trades)} (buy {types['buy']}, sell {types['sell']}), journal {len(b['journal'])}, "
                  f"inside window {inside}/{len(moments)}, with words {worded} ({worded / len(trades):.1%}), zones {dict(zones)}, "
                  f"journal offsets {dict(journal_zones)} {'PASS' if good else 'FAIL'}")
    key = books["habits"]["key"]
    scheduled = sum(k["event_time"] for k in key["trades"])
    after_move = 0
    for t in books["habits"]["raw"]["ledgerData"]["trades"]:
        moment = parse_at(t["occurredAt"])
        s = candles.series[t["assetSymbol"]]
        ms = to_ms(moment)
        hour = ms - ms % HOUR_MS
        for back in range(0, 49):
            m = s.change(hour - back * HOUR_MS, 168)
            if m is not None and abs(m) > 0.10:
                after_move += 1
                break
    n = len(key["trades"])
    line(out, f"  trades drawn from the 48 hours after a >10% 7-day move: {scheduled} ({scheduled / n:.1%}); "
              f"trades that happen to sit in such 48 hours in the end: {after_move} ({after_move / n:.1%})")
    return ok


def s2(books: dict, out: list[str]) -> bool:
    line(out, "S-2 money")
    ok = True
    for name, b in books.items():
        data = b["raw"]["ledgerData"]
        deposits = [c for c in data["cashEvents"] if c["type"] == "deposit"]
        others = [c for c in data["cashEvents"] if c["type"] != "deposit"]
        cash, min_cash, holdings, min_hold = Decimal(0), None, defaultdict(Decimal), Decimal(0)
        events = [(parse_at(c["occurredAt"]), 0, c) for c in deposits] + [(parse_at(t["occurredAt"]), 1, t) for t in data["trades"]]
        for _, kind, item in sorted(events, key=lambda e: (e[0], e[1])):
            if kind == 0:
                cash += Decimal(item["amount"])
                continue
            total, fee, qty = Decimal(item["totalValue"]), Decimal(item["fee"]), Decimal(item["quantity"])
            if item["type"] == "buy":
                cash -= total + fee
                holdings[item["assetSymbol"]] += qty
            else:
                cash += total - fee
                holdings[item["assetSymbol"]] -= qty
            min_cash = cash if min_cash is None else min(min_cash, cash)
            min_hold = min(min_hold, min(holdings.values()))
        fees_ok = all(abs(Decimal(t["fee"]) - Decimal(t["totalValue"]) * Decimal("0.001")) <= Decimal("0.00000001") for t in data["trades"])
        good = len(deposits) == 1 and Decimal(deposits[0]["amount"]) == 10000 and deposits[0]["occurredAt"].startswith("2024-12-25") \
            and not others and min_cash >= 0 and min_hold >= 0 and fees_ok
        ok &= good
        values = sorted(Decimal(t["totalValue"]) for t in data["trades"])
        line(out, f"  {name}: deposits {len(deposits)} × {deposits[0]['amount']} USDT on {deposits[0]['occurredAt']}, other cash events {len(others)}; "
                  f"lowest cash {min_cash:.2f} USDT, lowest holding {min_hold}, fees 0.1% {fees_ok}; cash at the end {cash:.2f} USDT; "
                  f"trade value min {values[0]:.2f} / median {values[len(values) // 2]:.2f} / max {values[-1]:.2f} {'PASS' if good else 'FAIL'}")
    return ok


def s3(books: dict, candles: Candles, out: list[str]) -> bool:
    line(out, "S-3 prices inside that hour's candle")
    ok = True
    for name, b in books.items():
        outside, checked = [], 0
        for t in b["raw"]["ledgerData"]["trades"]:
            s = candles.series[t["assetSymbol"]]
            ms = to_ms(parse_at(t["occurredAt"]))
            i = s.row(ms - ms % HOUR_MS)
            price = Decimal(t["price"])
            checked += 1
            if i is None or not (Decimal(repr(float(s.low[i]))) <= price <= Decimal(repr(float(s.high[i])))):
                outside.append(t["id"])
        ok &= not outside
        line(out, f"  {name}: {checked} trades checked, {len(outside)} outside {'PASS' if not outside else 'FAIL'}")
    return ok


def s4(books: dict, bank: dict, candles: Candles, out: list[str]) -> bool:
    line(out, "S-4 words agree with the market")
    sentences = {s["id"]: s for s in bank["sentences"]}
    ok = True
    for name, b in books.items():
        trades = {t["id"]: t for t in b["raw"]["ledgerData"]["trades"]}
        journal = {j["id"]: j for j in b["journal"]}
        counts, bad = Counter(), []
        items = [("trade", k) for k in b["key"]["trades"] if k.get("template")] + [("journal", k) for k in b["key"]["journal"]]
        for kind, k in items:
            s = sentences[k["template"]]
            if kind == "trade":
                row = trades[k["id"]]
                text, asset, moment = row["note"], row["assetSymbol"], parse_at(row["occurredAt"])
            else:
                row = journal[k["id"]]
                text, asset, moment = row["text"], row["asset"], parse_at(row["at"])
            moves = candles.moves(asset or "BTC", moment)
            if S.fill_text(s, k["slots"]) != text:
                bad.append(f"{k['id']} text differs from its sentence")
            if "coin" in s["slots"] and k["slots"].get("coin") != asset:
                bad.append(f"{k['id']} coin slot {k['slots'].get('coin')} vs asset {asset}")
            if s["market"] != "any":
                counts[s["market"]] += 1
                m7 = moves["7d"]
                if m7 is None or (s["market"] == "rise" and not m7 > 0) or (s["market"] == "drop" and not m7 < 0):
                    bad.append(f"{k['id']} {s['market']} sentence at 7-day move {m7}")
            if s.get("min_move") and (moves["7d"] is None or abs(moves["7d"]) * 100 < s["min_move"]):
                bad.append(f"{k['id']} needs a move of {s['min_move']}% but had {moves['7d']}")
            if "pct" in s["slots"]:
                counts["pct"] += 1
                spec = s["slots"]["pct"]
                real = moves[spec["window"]]
                rounded = round(real * 100)
                wanted = f"{abs(rounded)}%"
                sign_ok = rounded > 0 if spec["sign"] == "up" else rounded < 0
                if k["slots"].get("pct") != wanted or not sign_ok or wanted not in text:
                    bad.append(f"{k['id']} pct {k['slots'].get('pct')} vs real {real:+.4f} ({spec['window']})")
        ok &= not bad
        line(out, f"  {name}: rise sentences {counts['rise']}, drop sentences {counts['drop']}, filled percentages {counts['pct']}; "
                  f"violations {len(bad)} {'PASS' if not bad else 'FAIL'}")
        for item in bad[:10]:
            line(out, f"    {item}")
    return ok


def s5(books: dict, data_dir: Path, out: list[str]) -> bool:
    line(out, "S-5 the ledger reads them")
    ok = True
    for name, b in books.items():
        strict = subprocess.run(["ledger-mirror", "--data-dir", str(data_dir), "strict-check", str(b["backup_path"])], capture_output=True, text=True)
        coverage = subprocess.run(["ledger-mirror", "--data-dir", str(data_dir), "coverage", str(b["backup_path"])], capture_output=True, text=True)
        match = re.search(r"With words \(the trader's own text\): (\d+)", coverage.stdout)
        with_words = int(match.group(1)) if match else -1
        worded = sum(bool(t.get("note")) for t in b["raw"]["ledgerData"]["trades"])
        good = strict.returncode == 0 and "no problems found" in strict.stdout and with_words == worded == len(b["notes"])
        ok &= good
        line(out, f"  {name}: {strict.stdout.strip()} | coverage with words {with_words}, trades with a sentence {worded}, "
                  f"notes_fields lines {len(b['notes'])} {'PASS' if good else 'FAIL'}")
    return ok


def s6_books(books: dict, out: list[str]) -> bool:
    bad, total = 0, 0
    for b in books.values():
        for record in b["notes"] + b["journal_fields"]:
            for e in record["fields"].get("evidence", []):
                total += 1
                bad += not quote_in_note(record["note"], e["quote"])
    line(out, f"  evidence quotes found verbatim in the filled sentences (both books): {total - bad}/{total} {'PASS' if bad == 0 else 'FAIL'}")
    return bad == 0


def right_share(scores: list[float]) -> float | None:
    return sum(x > 0 for x in scores) / len(scores) if scores else None


def s7(books: dict, bank: dict, candles: Candles, data_dir: Path, out: list[str]) -> dict:
    from ledger_mirror.backup import trades_frame
    from ledger_mirror.outcomes import score_trades

    line(out, "S-7 do the habits show (30-day share right; grouped by the EXTRACTED fields; usual = every due entry of that kind)")
    fingerprints = {h: S.five(fp) for h, fp in bank["fingerprints"].items()}
    now = datetime.now(timezone.utc)
    result = {}
    for name, b in books.items():
        backup = load_backup(b["backup_path"])
        frame = trades_frame(backup)
        store = CandleStore(data_dir, offline=True)
        markets = {a: ("binance", f"{a}USDT") for a in frame["asset_symbol"].unique()}
        scored = score_trades(frame, store, markets, horizons=(30,), now=now)
        score = dict(zip(scored["trade_id"], scored["score_30d"]))
        kind = dict(zip(scored["trade_id"], scored["type"]))
        fields = {r["trade_id"]: S.five(r["fields"]) for r in b["notes"]}
        usual = {side: [v for t, v in score.items() if kind[t] == side and v == v] for side in ("buy", "sell")}
        # journal: direction from the extracted fields (50A D-3c), score from the close of the entry's hour
        jscore, jdir, jfields = {}, {}, {}
        for j, jf in zip(b["journal"], b["journal_fields"]):
            f = jf["fields"]
            direction = S.direction_of(f)
            s = candles.series[j["asset"] or "BTC"]
            moment = parse_at(j["at"])
            ms = to_ms(moment)
            base = s.close_of(ms - ms % HOUR_MS)
            v = S.outcome(s, moment, base, -1.0 if direction == "sell" else 1.0, now) if direction else None
            jscore[j["id"]], jdir[j["id"]], jfields[j["id"]] = v, direction, S.five(f)
        jusual = {d: [v for i, v in jscore.items() if jdir[i] == d and v is not None] for d in ("buy", "sell")}
        rows = {}
        for habit in HABITS:
            fp = fingerprints[habit]
            for side in ("buy", "sell"):
                group = [score[t] for t, f in fields.items() if f == fp and kind[t] == side and score[t] == score[t]]
                if group:
                    rows[(habit, "trade", side)] = (group, usual[side])
                jgroup = [jscore[i] for i, f in jfields.items() if f == fp and jdir[i] == side and jscore[i] is not None]
                if jgroup:
                    rows[(habit, "journal", side)] = (jgroup, jusual[side])
        result[name] = {}
        for (habit, source, side), (group, base) in sorted(rows.items()):
            g, u = right_share(group), right_share(base)
            diff = (g - u) * 100
            result[name][(habit, source)] = diff
            if name == "habits":
                if habit in ("H1", "H2", "H3"):
                    verdict = "PASS" if diff <= -15 else "FAIL"
                    rule = "≤ −15"
                elif habit == "H5":
                    verdict = "PASS" if diff >= 15 else "FAIL"
                    rule = "≥ +15"
                else:
                    verdict = "PASS" if abs(diff) <= 5 else "FAIL"
                    rule = "within ±5"
            else:
                verdict = "within ±8" if abs(diff) <= 8 else "OUTSIDE ±8 (reported, not a stop)"
                rule = "±8"
            line(out, f"  {name:8} {habit} {source:7} {side:4}: group {sum(x > 0 for x in group)}/{len(group)} = {g:.1%}, "
                      f"usual {sum(x > 0 for x in base)}/{len(base)} = {u:.1%}, difference {diff:+.1f} pp (line {rule}) {verdict}")
    return result


def real_sentences(paths: list[Path]) -> list[str]:
    """The trader's sentences: ``text`` of a notes_sources JSON, or the 当时的一句话 cells of a recall sheet."""
    found: list[str] = []
    for p in paths:
        if p.suffix == ".json":
            found += [v["text"] for v in json.loads(p.read_text(encoding="utf-8")).values()]
            continue
        column = None
        for raw in p.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in raw.strip().strip("|").split("|")] if raw.strip().startswith("|") else None
            if cells is None:
                column = None
                continue
            if "当时的一句话" in cells:
                column = cells.index("当时的一句话")
                continue
            if column is not None and column < len(cells) and not re.fullmatch(r":?-{2,}:?", cells[column] or "--"):
                if cells[column] not in ("", "—", "-"):
                    found.append(cells[column])
    return found


def s8(bank: dict, tiny: dict, summary_path: Path, real_paths: list[Path], private_dir: Path, out: list[str]) -> bool:
    line(out, "S-8 privacy")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    line(out, f"  habit_summary.json keys: {', '.join(summary)}")
    line(out, f"  nested keys: " + "; ".join(f"{k}: {', '.join(map(str, v))}" for k, v in summary.items() if isinstance(v, dict)))
    norm = lambda s: re.sub(r"\s+", "", s)  # noqa: E731
    sentences_real = real_sentences(real_paths)
    line(out, f"  real sentences compared against: {len(sentences_real)} (texts only, from {len(real_paths)} files)")
    real = "\n".join(norm(x) for x in sentences_real)
    overlaps = []
    assets = ["SOL", "BTC", "ETH", "ADA", "NIGHT", "DOGE", "WCT", "POL"]
    for source, b in (("bank", bank), ("tiny_bank", tiny)):
        for s in b["sentences"]:
            for coin in assets:
                for blogger in b["bloggers"]:
                    values = {k: v for k, v in {"coin": coin, "blogger": blogger}.items() if k in s["slots"]}
                    t = norm(S.fill_text(s, values))
                    hit = next((t[i:i + 8] for i in range(len(t) - 7) if t[i:i + 8] in real), None)
                    if hit:
                        overlaps.append((source, s["id"], hit))
                        break
    line(out, f"  sentences sharing 8 consecutive characters with a real sentence: {len(overlaps)} {'PASS' if not overlaps else 'FAIL'}")
    for item in overlaps[:10]:
        line(out, f"    {item}")
    # the repository must not hold anything from the private directory
    files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=REPO, capture_output=True, text=True).stdout.split("\n")
    repo_text = ""
    for f in files:
        path = REPO / f
        if f and path.is_file() and path.stat().st_size < 2_000_000:
            try:
                repo_text += path.read_text(encoding="utf-8") + "\n"
            except UnicodeDecodeError:
                pass
    repo_norm = norm(repo_text)
    real_windows = {s[i:i + 8] for s in (norm(x) for x in sentences_real) for i in range(len(s) - 7)}
    real_in_repo = sum(1 for w in real_windows if w in repo_norm)
    bank_in_repo = sum(norm(s["text"]) in repo_norm for s in bank["sentences"])
    numbers = [f"{v}" for d in summary.values() if isinstance(d, dict) for v in d.values() if isinstance(v, float) and len(f"{v}") >= 6]
    numbers_in_repo = sum(n in repo_text for n in numbers)
    simulated = set()
    for folder in ("habits", "control"):
        for r in read_jsonl(private_dir / folder / "notes_fields.jsonl")[:200]:
            simulated.add(norm(r["note"]))
    tiny_texts = {norm(s["text"]) for s in tiny["sentences"]}
    simulated_in_repo = sum(1 for t in simulated if t not in tiny_texts and len(t) >= 8 and t in repo_norm)
    good = not overlaps and real_in_repo == 0 and bank_in_repo == 0 and numbers_in_repo == 0 and simulated_in_repo == 0
    line(out, f"  repository files scanned: {len([f for f in files if f])}; 8-character pieces of real sentences found in them: {real_in_repo}; "
              f"bank sentences found: {bank_in_repo}; habit-summary numbers found: {numbers_in_repo}/{len(numbers)}; "
              f"simulated notes found (tiny-bank sentences excepted): {simulated_in_repo} {'PASS' if good else 'FAIL'}")
    line(out, f"  bloggers ({len(bank['bloggers'])}, all invented): {'、'.join(bank['bloggers'])}")
    return good


def s9(out: list[str]) -> bool:
    line(out, "S-9 repository")
    stat = subprocess.run(["git", "diff", "--stat", "main"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    names = subprocess.run(["git", "diff", "--name-only", "main"], cwd=REPO, capture_output=True, text=True).stdout.split()
    untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=REPO, capture_output=True, text=True).stdout.split()
    only_samples = all(n.startswith("samples/simulated/") for n in names + untracked)
    for text in stat.splitlines():
        line(out, f"  {text}")
    line(out, f"  changed or new paths outside samples/simulated/: {[n for n in names + untracked if not n.startswith('samples/simulated/')]}")
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=REPO, capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    line(out, f"  pytest -q: {summary}")
    log = subprocess.run(["git", "log", "main..HEAD", "--format=%h %an <%ae> | %cn <%ce> | %s%n%b%x00"], cwd=REPO, capture_output=True, text=True).stdout
    commits = [c.strip() for c in log.split("\x00") if c.strip()]
    signed_ok = True
    for c in commits:
        first = c.splitlines()[0]
        body = "\n".join(c.splitlines()[1:])
        clean = "Zhen Zhu <gyyhyyi@gmail.com> | Zhen Zhu <gyyhyyi@gmail.com>" in first and not re.search(
            r"co-authored-by|anthropic|openai|claude|generated with|chatgpt|copilot", body + first, re.IGNORECASE)
        signed_ok &= clean
        line(out, f"  commit {first} — {'clean' if clean else 'NOT CLEAN'}")
    good = only_samples and "139 passed" in summary and signed_ok
    line(out, f"  {'PASS' if good else 'FAIL'}")
    return good


def s10(books: dict, data_dir: Path, private_dir: Path, bank: dict, out: list[str]) -> bool:
    line(out, "S-10 smoke with the existing commands, habits book")
    b = books["habits"]
    work = private_dir / "habits"
    link = work / "candles"
    if not link.exists():
        link.symlink_to(data_dir.resolve() / "candles")
    common = ["ledger-mirror", "--data-dir", str(work)]
    mirror = subprocess.run(common + ["mirror", str(b["backup_path"]), "--fields", str(work / "notes_fields.jsonl"),
                                      "--charts-dir", str(work / "charts")], capture_output=True, text=True)
    first = mirror.stdout.strip().splitlines()[:1]
    line(out, f"  mirror exit {mirror.returncode}; first line: {first[0] if first else mirror.stderr.strip()[:200]}")
    in_bank = any(re.sub(r"\s+", "", FRESH_CHASE) == re.sub(r"\s+", "", s["text"]) for s in bank["sentences"])
    look = subprocess.run(common + ["look", str(b["backup_path"]), FRESH_CHASE, "--fields", str(work / "notes_fields.jsonl")],
                          capture_output=True, text=True)
    text = look.stdout
    fields_line = next((x for x in text.splitlines() if x.startswith("Fields:")), "")
    line(out, f"  look sentence (written for this check, not in the bank: {not in_bank}): {FRESH_CHASE}")
    line(out, f"  look exit {look.returncode}; {fields_line}")
    for x in text.splitlines():
        if x.strip() and not x.startswith("Fields:"):
            line(out, f"    | {x}")
    similar = re.search(r"Similar past moments: (\d+)", text)
    section = text.split("were buys.", 1)[1].split("were sells.", 1)[0] if "were buys." in text else ""
    buys = re.search(r"Of those, (\d+) were buys\.", text)
    due30 = re.search(r"30 days later: (\d+) due, (\d+) turned out right", section)
    similar_buys = int(buys.group(1)) if buys else None
    share = f"{int(due30.group(2))}/{int(due30.group(1))} = {int(due30.group(2)) / int(due30.group(1)):.1%}" if due30 else "—"
    good = mirror.returncode == 0 and look.returncode == 0 and not in_bank and similar_buys is not None and similar_buys >= 20
    line(out, f"  similar moments {similar.group(1) if similar else '—'}, of which buys {similar_buys} (line ≥ 20); "
              f"buys right after 30 days {share} {'PASS' if good else 'FAIL'}")
    return good


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    b = sub.add_parser("bank")
    b.add_argument("--bank", required=True)
    b.add_argument("--fields", required=True)
    b.add_argument("--out", default=None, help="append the report to this file (e.g. s6_rounds.txt)")
    b.add_argument("--label", default="", help="a heading for the appended report")
    k = sub.add_parser("books")
    k.add_argument("--dir", required=True, help="the directory holding habits/, control/, bank.json, bank_fields.jsonl, habit_summary.json")
    k.add_argument("--data-dir", required=True, help="the candle cache directory")
    k.add_argument("--real", action="append", default=[], help="a file with the real sentences (read to compare only)")
    k.add_argument("--skip-look", action="store_true")
    k.add_argument("--out", default=None, help="also write the report here (checks.txt)")
    args = parser.parse_args(argv)
    out: list[str] = []
    if args.mode == "bank":
        report = bank_report(S.load_bank(args.bank), S.load_bank_fields(args.fields), out)
        if args.out:
            with Path(args.out).expanduser().open("a", encoding="utf-8") as handle:
                handle.write(f"== {args.label or 'bank check'} ==\n" + "\n".join(out) + "\n")
        print("REWRITE_IDS=" + ",".join(report["rewrite"] + report["other"] + report["evidence"] + report["missing"]))
        return 0 if report["ok"] else 1

    folder = Path(args.dir).expanduser()
    bank = S.load_bank(folder / "bank.json")
    fields = S.load_bank_fields(folder / "bank_fields.jsonl")
    tiny = S.load_bank(Path(__file__).with_name("tiny_bank.json"))
    books = {name: load_book(folder / name) for name in ("habits", "control")}
    assets = [a["symbol"] for a in books["habits"]["raw"]["ledgerData"]["assets"]]
    data_dir = Path(args.data_dir).expanduser()
    candles = Candles(data_dir, assets)
    line(out, f"51 simulated ledger self-check, {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC; coins {', '.join(assets)}")
    results = {}
    results["S-1"] = s1(books, candles, out)
    results["S-2"] = s2(books, out)
    results["S-3"] = s3(books, candles, out)
    results["S-4"] = s4(books, bank, candles, out)
    results["S-5"] = s5(books, data_dir, out)
    line(out, "S-6 fingerprints and evidence")
    rounds = folder / "s6_rounds.txt"
    if rounds.exists():
        line(out, "  (earlier rounds, as written by `selfcheck.py bank --out`)")
        for x in rounds.read_text(encoding="utf-8").splitlines():
            line(out, "  | " + x)
        line(out, "  (final bank)")
    s6_bank = bank_report(bank, fields, out)
    results["S-6"] = s6_bank["ok"] & s6_books(books, out)
    s7_result = s7(books, bank, candles, data_dir, out)
    h = s7_result["habits"]
    results["S-7"] = all(
        (h[(x, src)] <= -15 if x in ("H1", "H2", "H3") else h[(x, src)] >= 15 if x == "H5" else abs(h[(x, src)]) <= 5)
        for (x, src) in h
    )
    results["S-8"] = s8(bank, tiny, folder / "habit_summary.json", [Path(p).expanduser() for p in args.real], folder, out)
    results["S-9"] = s9(out)
    if not args.skip_look:
        results["S-10"] = s10(books, data_dir, folder, bank, out)
    line(out, "")
    line(out, "Summary: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in results.items()))
    if args.out:
        Path(args.out).expanduser().write_text("\n".join(out) + "\n", encoding="utf-8")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
