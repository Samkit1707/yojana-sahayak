"""Phase 2 (METHOD.md): fine-tune Gemma 3 4B PT with AutoScientist on the verified train split.

  uv run python scripts/phase2_autoscientist.py prepare     # train split -> raw dataset upload (free)
  uv run python scripts/phase2_autoscientist.py recommend   # recommend_hyperparams (free, no launch)
  uv run python scripts/phase2_autoscientist.py launch --approved   # starts the run (spends credits; owner OK only)
  uv run python scripts/phase2_autoscientist.py status      # one status line (iterations, best win rate)
  uv run python scripts/phase2_autoscientist.py cancel      # autoscientist.cancel
  uv run python scripts/phase2_autoscientist.py download    # best model artifact info -> results/autoscientist_download.json

State: results/autoscientist_state.json. Resolved run settings: results/autoscientist_run.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import evaluate  # noqa: E402,F401  (loads .env)

from adaption import Adaption  # noqa: E402

STATE = ROOT / "results" / "autoscientist_state.json"
TRAIN = ROOT / "data" / "upload" / "phase2_train.jsonl"
MODEL = "google/gemma-3-4b-pt"
SETTINGS = {"model": MODEL, "training_method": "instruction", "augmentation_domain_rows": 0,
            "augmentation_general_rows": 0, "max_iterations": 2}


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**kw) -> None:
    s = state()
    s.update(kw)
    STATE.write_text(json.dumps(s, indent=2, ensure_ascii=False, default=str) + "\n")


def dump(x):
    return x.model_dump() if hasattr(x, "model_dump") else x


def cmd_prepare() -> None:
    rows = [json.loads(l) for l in (ROOT / "data" / "final_verified.jsonl").open()]
    train = [r for r in rows if r["split"] == "train"]
    TRAIN.parent.mkdir(exist_ok=True)
    TRAIN.write_text("".join(json.dumps({"id": r["id"], "prompt": r["instruction"], "completion": r["response"]},
                                        ensure_ascii=False) + "\n" for r in train))
    if "dataset_id" not in state():
        d = dump(Adaption().datasets.upload_file(TRAIN, name="yojana-phase2-train", processing_mode="raw",
                                                 column_mapping={"prompt": "prompt", "completion": "completion"}))
        save(dataset_id=d.get("dataset_id") or d.get("id"), train_rows=len(train), upload=d)
    print(json.dumps({"train_rows": len(train), "dataset_id": state()["dataset_id"]}))


def cmd_recommend() -> None:
    r = dump(Adaption().autoscientist.recommend_hyperparams(dataset_id=state()["dataset_id"], model=MODEL,
                                                             augmentation_domain_rows=0, augmentation_general_rows=0))
    save(recommended=r)
    print(json.dumps(r, indent=2, default=str))


def cmd_launch(flags: list[str]) -> None:
    if "--approved" not in flags:
        sys.exit("launch spends credits: needs the owner's OK (pass --approved)")
    if "run_id" in state():
        sys.exit(f"already launched: {state()['run_id']}")
    r = dump(Adaption().autoscientist.create(dataset_id=state()["dataset_id"], **SETTINGS,
                                             idempotency_key="yojana-phase2-gemma3-4b-pt-v1"))
    save(run_id=r.get("id"), launched=r)
    (ROOT / "results" / "autoscientist_run.json").write_text(json.dumps(r, indent=2, default=str) + "\n")
    print(json.dumps(r, indent=2, default=str))
    if any((r.get(k) or 0) > 0 for k in ("augmentation_domain_rows",)):
        Adaption().autoscientist.cancel(r["id"])
        sys.exit("domain augmentation > 0 in the resolved run: CANCELLED (METHOD.md Phase 2)")


def cmd_status() -> None:
    r = dump(Adaption().autoscientist.get(state()["run_id"]))
    print(json.dumps({k: r.get(k) for k in ("status", "iterations_completed", "max_iterations", "best_win_rate",
                                            "target_win_rate", "error", "download_available", "model", "created_at", "completed_at")}, default=str))


def cmd_cancel() -> None:
    r = dump(Adaption().autoscientist.cancel(state()["run_id"]))
    save(cancelled=r)
    print(json.dumps(r, default=str)[:500])


def cmd_download() -> None:
    r = dump(Adaption().autoscientist.download(state()["run_id"]))
    (ROOT / "results" / "autoscientist_download.json").write_text(json.dumps(r, indent=2, default=str) + "\n")
    print(json.dumps(r, indent=2, default=str))


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:]
    cmd_launch(rest) if cmd == "launch" else globals()[f"cmd_{cmd}"]()
