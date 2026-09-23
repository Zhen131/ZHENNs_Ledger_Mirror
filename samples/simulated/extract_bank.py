"""Step 2 of the simulated ledger: break every sentence of the bank into fields, once.

Each sentence (its slots filled with their default values) goes through the
same ``ExtractionPipeline`` as ``ledger-mirror extract``. One JSON line per
sentence is written to ``bank_fields.jsonl``. The run can be stopped and
restarted: sentences already in the output are skipped unless their text
changed, and ``--ids`` re-extracts only the named ones (after a rewrite).

    python samples/simulated/extract_bank.py \\
        --bank ~/Downloads/ledger-mirror-private/simulated/bank.json \\
        --out ~/Downloads/ledger-mirror-private/simulated/bank_fields.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from ledger_mirror.agents.client import DEFAULT_MODEL, LocalModel
from ledger_mirror.agents.pipeline import ExtractionPipeline


def load_bank(path: Path) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw["sentences"] if isinstance(raw, dict) else raw


def load_done(path: Path) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                done[record["id"]] = record
    return done


def write_all(path: Path, records: dict[str, dict], order: list[str]) -> None:
    lines = [json.dumps(records[i], ensure_ascii=False) for i in order if i in records]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bank", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ids", default=None, help="comma-separated sentence ids to (re-)extract")
    args = parser.parse_args(argv)

    bank = load_bank(Path(args.bank).expanduser())
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    done = load_done(out)
    order = [s["id"] for s in bank]
    wanted = set(args.ids.split(",")) if args.ids else None
    todo = [
        s for s in bank
        if (wanted is not None and s["id"] in wanted)
        or (wanted is None and (s["id"] not in done or done[s["id"]]["text"] != s["text"]))
    ]
    pipeline = ExtractionPipeline(LocalModel(model=args.model))
    started = time.perf_counter()
    print(f"{len(todo)} sentence(s) to extract, {len(bank) - len(todo)} kept", flush=True)
    for index, sentence in enumerate(todo, start=1):
        began = time.perf_counter()
        run = pipeline.run(sentence["text"])
        seconds = time.perf_counter() - began
        done[sentence["id"]] = {
            "id": sentence["id"],
            "text": sentence["text"],
            "fields": run.fields.model_dump(),
            "rounds": run.rounds,
            "accepted": run.accepted,
            "problems": [h.problems for h in run.history],
            "repaired": run.repaired,
            "dropped": run.dropped,
            "seconds": round(seconds, 2),
        }
        write_all(out, done, order)
        f = run.fields
        print(
            f"[{index}/{len(todo)}] {sentence['id']} {seconds:5.1f}s "
            f"{f.valence.value}/{f.arousal.value}/{f.intent.value}/{f.reason.value}/{f.expectation.value}",
            flush=True,
        )
    elapsed = time.perf_counter() - started
    if todo:
        print(f"done: {len(todo)} sentence(s) in {elapsed:.0f}s, {elapsed / len(todo):.1f}s each")
    return 0


if __name__ == "__main__":
    sys.exit(main())
