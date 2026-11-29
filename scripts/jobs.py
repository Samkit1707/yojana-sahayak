"""Shared runner for long per-row jobs (owner rule, 2026-11-29).

* prints progress every 50 rows (flush=True): rows done / total, keep / drop so far
* checkpoints each finished row to a JSONL file, so a restart resumes instead of starting over
* runs WORKERS concurrent calls (default 12; owner range 8-16; override with JOBS_WORKERS)

The checkpoint holds the function's JSON result per key. Delete the file to force a fresh run.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Iterable

WORKERS = max(8, min(16, int(os.environ.get("JOBS_WORKERS", "12"))))
EVERY = 50


def run_rows(label: str, items: list, key: Callable, fn: Callable, ckpt: Path,
             kept: Callable[[object], bool] = lambda res: res is not None,
             workers: int = WORKERS) -> list:
    """Return fn(item) for every item, in input order. Results must be JSON-serialisable."""
    ckpt.parent.mkdir(parents=True, exist_ok=True)
    done: dict[str, object] = {}
    if ckpt.exists():
        for line in ckpt.open(encoding="utf-8"):
            try:
                rec = json.loads(line)
                done[rec["k"]] = rec["v"]
            except (ValueError, KeyError):
                continue  # a half-written last line after a crash
    keys = [str(key(x)) for x in items]
    if len(set(keys)) != len(keys):
        raise ValueError(f"{label}: duplicate keys, checkpoint would be ambiguous")
    todo = [(k, x) for k, x in zip(keys, items) if k not in done]
    total = len(items)
    n_keep = sum(bool(kept(done[k])) for k in keys if k in done)
    n_done = total - len(todo)
    if n_done:
        print(f"[{label}] resuming: {n_done}/{total} already in {ckpt.name}", flush=True)
    lock = threading.Lock()
    with ckpt.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fn, x): k for k, x in todo}
        for f in as_completed(futs):
            k = futs[f]
            v = f.result()  # an exception stops the job; finished rows stay in the checkpoint
            with lock:
                fh.write(json.dumps({"k": k, "v": v}, ensure_ascii=False) + "\n")
                fh.flush()
                done[k] = v
                n_done += 1
                n_keep += bool(kept(v))
                if n_done % EVERY == 0 or n_done == total:
                    print(f"[{label}] {n_done}/{total} done, keep {n_keep}, drop {n_done - n_keep}", flush=True)
    return [done[k] for k in keys]
