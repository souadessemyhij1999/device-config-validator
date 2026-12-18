"""Charts for the README, from the files in results/.

    python scripts/make_figures.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES, OUT = ROOT / "results", ROOT / "assets"

# reference palette: categorical slots 1 and 2, fixed status colours, text inks, light surface
BLUE, ORANGE = "#257de0", "#f47230"
GOOD, CRITICAL = "#0aac23", "#dc3c3d"
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"


def style():
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
        "text.color": INK, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
        "font.family": "DejaVu Sans", "font.size": 10.5, "axes.titlesize": 13, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "legend.frameon": False,
    })


def tdd_history():
    rows = list(csv.DictReader(open(RES / "tdd_history.csv", encoding="utf-8")))
    rows = [r for r in rows if int(r["tests"]) > 0]
    x = range(len(rows))
    passed = [int(r["passed"]) for r in rows]
    failing = [int(r["failing"]) for r in rows]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.bar(x, passed, width=0.72, color=GOOD, edgecolor=SURFACE, linewidth=2, label="passing")
    ax.bar(x, failing, width=0.72, bottom=passed, color=CRITICAL, edgecolor=SURFACE, linewidth=2,
           label="failing (written before the code)")
    labels = {"red": "red", "green": "green", "refactor": "refactor"}
    for i, r in enumerate(rows):
        total = int(r["tests"])
        if r["kind"] == "red" and int(r["failing"]):
            ax.text(i, total + 6, f"+{r['failing']}", ha="center", va="bottom", fontsize=9, color=CRITICAL,
                    fontweight="bold")
        label = labels.get(r["kind"]) or ("tests" if r["subject"].startswith("test") else "docs")
        ax.text(i, -14, label, ha="center", va="top", fontsize=8.5, rotation=90,
                color=CRITICAL if r["kind"] == "red" else (GOOD if r["kind"] == "green" else INK2))
    ax.set_xticks(list(x), [r["commit"] for r in rows], fontsize=8, rotation=90, color=INK2)
    ax.tick_params(axis="x", pad=52, length=0)
    ax.set_ylim(-4, max(int(r["tests"]) for r in rows) * 1.2)
    ax.set_ylabel("tests in the suite")
    ax.set_title("Red, then green: every commit replayed", pad=34)
    ax.text(0, 1.03, "Each red commit adds tests for code that does not exist yet; the next commit makes them pass.\n"
            "The last steps come from fault injection and mutation testing.",
            transform=ax.transAxes, fontsize=9.5, color=INK2, va="bottom")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", bbox_to_anchor=(0, 0.98))
    first_fi = next(i for i, r in enumerate(rows) if "fault-injection" in r["subject"])
    last = next(i for i, r in enumerate(rows) if "mutation testing" in r["subject"])
    ax.annotate("found by fault injection", xy=(first_fi, int(rows[first_fi]["tests"]) + 18),
                xytext=(first_fi - 4.2, int(rows[first_fi]["tests"]) + 55), fontsize=9, color=INK2,
                arrowprops={"arrowstyle": "->", "color": INK2, "lw": 1})
    ax.annotate("found by mutation testing", xy=(last, int(rows[last]["tests"]) + 6),
                xytext=(last - 5.2, int(rows[last]["tests"]) + 26), fontsize=9, color=INK2,
                arrowprops={"arrowstyle": "->", "color": INK2, "lw": 1})
    fig.tight_layout()
    fig.savefig(OUT / "tdd_history.png", dpi=200)
    plt.close(fig)


def dumbbell(ax, labels, before, after, xlabel):
    y = list(range(len(labels)))[::-1]
    for yi, b, a in zip(y, before, after, strict=True):
        ax.plot([b, a], [yi, yi], color=GRID, linewidth=3, zorder=1, solid_capstyle="round")
    ax.scatter(before, y, s=70, color=ORANGE, edgecolor=SURFACE, linewidth=2, zorder=3, label="before")
    ax.scatter(after, y, s=70, color=BLUE, edgecolor=SURFACE, linewidth=2, zorder=3, label="after")
    for yi, b, a in zip(y, before, after, strict=True):
        ax.text(max(a, b) + 1.2, yi, f"{a:.0f}%" if abs(a - b) < 0.5 else f"{b:.0f} → {a:.0f}%",
                va="center", fontsize=9, color=INK)
    ax.set_yticks(y, labels)
    ax.set_xlabel(xlabel)
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)


def fault_injection():
    before = json.loads((RES / "before_fix" / "fault_injection_summary.json").read_text())["per_fault"]
    after = json.loads((RES / "fault_injection_summary.json").read_text())["per_fault"]
    names = {"missing_required": "missing field", "wrong_type": "wrong type", "bad_format": "bad model/firmware format",
             "below_min": "below minimum", "above_max": "above maximum", "bad_enum": "misspelt option",
             "incompatible": "incompatible settings", "market_mismatch": "wrong supply for market",
             "power_overload": "heater over power budget", "old_firmware_feature": "feature needs newer firmware",
             "recalled_firmware": "recalled firmware", "unknown_field": "misspelt field name",
             "broken_json": "broken JSON"}
    keys = list(names)
    b = [100 * before[k]["exact"] for k in keys]
    a = [100 * after[k]["exact"] for k in keys]
    fig, ax = plt.subplots(figsize=(9, 5.6))
    dumbbell(ax, [f"{names[k]}  ({after[k]['expected_code']})" for k in keys], b, a,
             "share of faulty files where the injected fault is the only thing reported (%)")
    ax.set_xlim(35, 108)
    ax.set_title("Each mistake reported once: before and after the fix", pad=34)
    ax.text(0, 1.02, "5,600 generated configs, one injected fault each. Every fault was detected in both runs;\n"
            "the fix removed the duplicate reports.", transform=ax.transAxes, fontsize=9.5, color=INK2, va="bottom")
    ax.legend(loc="lower left", ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "fault_injection.png", dpi=200)
    plt.close(fig)


def mutation():
    before = json.loads((RES / "mutation_before_new_tests.json").read_text())
    after = json.loads((RES / "mutation_summary.json").read_text())
    mods = sorted(after["per_module"], key=lambda m: -after["per_module"][m]["mutants"])
    labels = [f"{m.split('/')[-1]}  ({after['per_module'][m]['mutants']})" for m in mods]
    b = [100 * before["per_module"][m]["score"] for m in mods] + [100 * before["total"]["score"]]
    a = [100 * after["per_module"][m]["score"] for m in mods] + [100 * after["total"]["score"]]
    labels.append(f"all modules  ({after['total']['mutants']})")
    fig, ax = plt.subplots(figsize=(9, 5.2))
    dumbbell(ax, labels, b, a, "mutants killed by the test suite (%)")
    ax.axhline(0.5, color=GRID, linewidth=1)
    ax.set_xlim(45, 110)
    ax.set_title("Mutation score: what 98% branch coverage did not show", pad=34)
    ax.text(0, 1.02, "219 small bugs planted one at a time (number per module in brackets). Before: the suite at\n"
            "98% branch coverage. After: tests added for the survivors.", transform=ax.transAxes, fontsize=9.5,
            color=INK2, va="bottom")
    ax.legend(loc="lower left", ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "mutation_score.png", dpi=200)
    plt.close(fig)


def main():
    style()
    OUT.mkdir(exist_ok=True)
    tdd_history()
    fault_injection()
    mutation()
    print("wrote", ", ".join(p.name for p in sorted(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
