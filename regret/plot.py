"""Draw the alternative lives: thin lines are single lives, the thick line is the middle one."""
from threading import Lock

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

COLORS = ("#257de0", "#f47230")
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e1e0d9"


one_picture = Lock()  # pyplot keeps one global state, and several runs can draw at the same time (many.py)


def draw_lives(*args, **kw) -> None:
    with one_picture:
        _draw(*args, **kw)


def _draw(result: dict, file, lines: int = 80, title="Net worth") -> None:
    first = result["paths"]["first_month"]
    biggest = max(np.median(w[-1]) for w in result["paths"]["wealth"])
    unit, word = (1e6, "million") if biggest >= 2e6 else (1e3, "thousand")
    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharey=True, facecolor="#fcfcfb")
    for ax, life, wealth, color in zip(axes, result["lives"], result["paths"]["wealth"], COLORS):
        x = (first + np.arange(len(wealth))) / 12
        w = wealth / unit
        ax.plot(x, w[:, :lines], color=color, alpha=0.18, linewidth=0.8)
        ax.plot(x, np.median(w, axis=1), color=color, linewidth=2.5)
        ax.annotate(f"{np.median(w[-1]):.{1 if unit == 1e6 else 0}f}", (x[-1], np.median(w[-1])), xytext=(6, 0),
                    textcoords="offset points", va="center", color=INK, weight="bold")
        ax.set_title(life["label"], loc="left", color=INK, fontsize=12)
        ax.set_facecolor("#fcfcfb")
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=MUTED, length=0)
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=6))
        ax.margins(x=0.06)
    axes[0].set_ylim(*np.array([np.percentile(result["paths"]["wealth"], 0.2), np.percentile(
        [w[-1] for w in result["paths"]["wealth"]], 99.5)]) / unit)
    fig.suptitle(f"{title}, {word}. Each thin line is one simulated life", x=0.01, ha="left", color=INK, fontsize=13)
    fig.tight_layout()
    fig.savefig(file, dpi=140)
    plt.close(fig)
