"""README hero chart: FINAL v2 vs seed (retrieval) and fine-tune vs base IT (no retrieval).

Numbers are read from results/ only:
  results/eval_before_after_test_v2_final_v2.json  (section 6c)
  results/phase2_eval.json                          (section 6d)
Writes results/hero_chart.png.
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ROOT = Path(__file__).resolve().parent.parent
BASE, NEW = "#9c9c9c", "#257de0"
TEXT, TEXT2 = "#191919", "#666666"
METRICS = [("fact_match", "Key facts\nfound"), ("all_facts_found", "All key\nfacts found"),
           ("overall_0_1", "Judge score\n(0–1)"), ("hallucination_rate", "Hallucination\n(lower is better)")]


def panel(ax, base: dict, new: dict, base_label: str, new_label: str, title: str) -> None:
    w = 0.36
    xs = range(len(METRICS))
    for off, summ, color, label in ((-w / 2, base, BASE, base_label), (w / 2, new, NEW, new_label)):
        vals = [summ[m] for m, _ in METRICS]
        bars = ax.bar([x + off for x in xs], vals, w - 0.03, color=color, label=label)
        fmt = [f"{v:.2f}" if m == "overall_0_1" else f"{v:.0%}" for (m, _), v in zip(METRICS, vals)]
        ax.bar_label(bars, labels=fmt, fontsize=8, padding=2, color=TEXT)
    ax.set_xticks(list(xs), [lbl for _, lbl in METRICS], fontsize=8, color=TEXT)
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.tick_params(axis="y", labelsize=8, colors=TEXT2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.set_title(title, fontsize=9.5, color=TEXT, loc="left")
    ax.legend(frameon=False, fontsize=8, loc="upper right")


def main() -> None:
    v2 = json.loads((ROOT / "results/eval_before_after_test_v2_final_v2.json").read_text())["summary"]
    p2 = json.loads((ROOT / "results/phase2_eval.json").read_text())["summary"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150)
    panel(a, v2["seed"], v2["final_v2"], "Seed (321 rows)", "FINAL v2 (1,433 rows)",
          "Knowledge base for retrieval (gemma-4-26b, top 3)")
    panel(b, p2["it"], p2["ft"], "Base gemma-3-4b-it", "AutoScientist fine-tune",
          "Gemma 3 4B, no retrieval")
    fig.suptitle("Frozen test set test_v2, 60 multi-part questions (Hindi + English)",
                 fontsize=10.5, color=TEXT, x=0.01, ha="left")
    fig.tight_layout()
    out = ROOT / "results/hero_chart.png"
    fig.savefig(out, facecolor="white")
    print(out)


if __name__ == "__main__":
    main()
