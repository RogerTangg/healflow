"""Aggregate the raw benchmark logs into summary CSVs and charts (PNG + SVG).

Statistics: each repeat runs the whole 10-task suite, so a "suite" figure is
the sum over the 10 tasks within one repeat; charts show the mean over
repeats with the standard deviation as an error bar.

Usage (from backend/):  uv run --group bench python -m benchmarks.charts
"""

import csv
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, PercentFormatter  # noqa: E402

from benchmarks.common import CHARTS, HAIKU, OPUS, RAW, SUMMARY, VERSIONS  # noqa: E402

# Light chart chrome + categorical slots 1-4 in fixed order (validated with the
# dataviz palette validator: CVD and normal-vision separation pass; three slots
# sit under 3:1 on white, so every bar carries a direct value label).
INK, INK_2 = "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600"]

VERSION_LABEL = {"v1": "V1 baseline", "v2": "V2 DOM refactor", "v3": "V3 UI redesign"}
MODE_LABEL = {
    "playwright": "Playwright (no healing)",
    "healflow_first": "HealFlow, first run",
    "healflow_patched": "HealFlow, after Auto-Patch",
    "llm_only": "LLM-only agent",
}

plt.rcParams.update(
    {
        "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 10,
        "text.color": INK,
        "axes.labelcolor": INK_2,
        "axes.edgecolor": AXIS,
        "axes.linewidth": 0.8,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.axisbelow": True,
        "legend.frameon": False,
        "svg.fonttype": "none",
        "figure.dpi": 100,
    }
)


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def mean_sd(values: list[float]) -> tuple[float, float]:
    if not values:
        return float("nan"), float("nan")
    return st.mean(values), (st.stdev(values) if len(values) > 1 else 0.0)


def save(fig: plt.Figure, name: str) -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    fig.savefig(CHARTS / f"{name}.png", dpi=200, bbox_inches="tight", facecolor="white")
    fig.savefig(CHARTS / f"{name}.svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  chart  {name}.png / .svg")


def write_csv(name: str, rows: list[dict]) -> None:
    if not rows:
        return
    SUMMARY.mkdir(parents=True, exist_ok=True)
    with (SUMMARY / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"  table  {name} ({len(rows)} rows)")


def grouped_bars(ax, groups, series, values, errors=None, fmt="{:.0f}", colors=SLOTS):
    """Vertical grouped columns with a value label on every cap (the relief for light hues)."""
    n = len(series)
    width = min(0.8 / n, 0.22)
    for i, name in enumerate(series):
        xs = [g + (i - (n - 1) / 2) * width for g in range(len(groups))]
        ys = values[i]
        err = errors[i] if errors else None
        ax.bar(
            xs, ys, width * 0.92, color=colors[i], label=name, yerr=err,
            error_kw={"ecolor": INK_2, "elinewidth": 1, "capsize": 2},
        )  # fmt: skip
        for x, y, e in zip(xs, ys, err or [0] * len(ys), strict=True):
            if y == y:  # not NaN
                ax.annotate(
                    fmt.format(y), (x, y + (e or 0)), xytext=(0, 3), textcoords="offset points",
                    ha="center", va="bottom", fontsize=8, color=INK,
                )  # fmt: skip
    ax.set_xticks(range(len(groups)), groups)
    ax.grid(axis="x", visible=False)


# --------------------------------------------------------------------------- #
# Experiment 1
# --------------------------------------------------------------------------- #


def exp1() -> None:
    rows = read(SUMMARY / "exp1_compression.csv")
    if not rows:
        print("exp1: no data (run benchmarks.exp1_compression first)")
        return
    print("exp1")
    # Sandbox pages: mean over the three versions; public pages as measured.
    pages: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        label = f"Sandbox {r['page']}" if r["source"] == "sandbox" else r["page"]
        pages[label].append(r)
    labels = list(pages)
    reps = ("raw_html_tokens", "cleaned_dom_tokens", "axtree_tokens")
    names = ("Raw HTML", "Cleaned DOM", "Distilled AXTree")
    vals = {k: [st.mean(float(r[k]) for r in pages[p]) for p in labels] for k in reps}

    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    h = 0.26
    for i, (k, name) in enumerate(zip(reps, names, strict=True)):
        ys = [y + (i - 1) * h for y in range(len(labels))]
        ax.barh(ys, vals[k], h * 0.88, color=SLOTS[i], label=name)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    for y, (raw, ax_tok) in enumerate(zip(vals["raw_html_tokens"], vals["axtree_tokens"], strict=True)):
        ax.annotate(
            f"{1 - ax_tok / raw:.0%} smaller", (ax_tok, y + h), xytext=(4, 0), textcoords="offset points",
            va="center", fontsize=8, color=INK,
        )  # fmt: skip
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Tokens per page (log scale, tiktoken o200k_base)")
    ax.set_title(
        "Context size: raw HTML vs cleaned DOM vs distilled AXTree", loc="left", fontsize=12, color=INK
    )
    ax.legend(loc="lower right", fontsize=9)
    save(fig, "exp1_compression")


# --------------------------------------------------------------------------- #
# Experiment 2
# --------------------------------------------------------------------------- #


def suites(rows: list[dict]) -> dict[tuple[str, str, str], dict[int, list[dict]]]:
    """(version, mode, model) -> repeat -> the task rows of that suite run."""
    out: dict[tuple[str, str, str], dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        out[(r["version"], r["mode"], r["model"])][int(r["repeat"])].append(r)
    return out


def suite_stats(by_repeat: dict[int, list[dict]], n_tasks: int) -> dict:
    complete = {k: v for k, v in by_repeat.items() if len(v) == n_tasks}  # full suites only

    def per(fn):  # noqa: E306
        return mean_sd([fn(rs) for rs in complete.values()])

    success = per(lambda rs: sum(int(r["success"]) for r in rs) / len(rs))
    seconds = per(lambda rs: sum(float(r["duration_ms"]) for r in rs) / 1000)
    tokens = per(lambda rs: sum(int(r["llm_input_tokens"]) + int(r["llm_output_tokens"]) for r in rs))
    cost = per(lambda rs: sum(float(r["cost_usd"]) for r in rs))
    calls = per(lambda rs: sum(int(r["llm_calls"]) for r in rs))
    healed = per(lambda rs: sum(int(r["healed_steps"]) for r in rs))
    fast = per(lambda rs: sum(int(r["fast_steps"]) for r in rs))
    return {
        "repeats": len(complete),
        "success_rate_mean": round(success[0], 4), "success_rate_sd": round(success[1], 4),
        "suite_seconds_mean": round(seconds[0], 2), "suite_seconds_sd": round(seconds[1], 2),
        "llm_tokens_mean": round(tokens[0], 1), "llm_tokens_sd": round(tokens[1], 1),
        "llm_calls_mean": round(calls[0], 1),
        "cost_usd_mean": round(cost[0], 5), "cost_usd_sd": round(cost[1], 5),
        "healed_steps_mean": round(healed[0], 1), "fast_steps_mean": round(fast[0], 1),
    }  # fmt: skip


def exp2_and_3() -> None:
    from benchmarks.tasks import TASKS

    n_tasks = len(TASKS)
    exp2 = read(RAW / "exp2_runs.csv")
    exp3 = read(RAW / "exp3_runs.csv")
    if not exp2:
        print("exp2: no data")
        return
    s2 = suites(exp2)
    s3 = suites(exp3)

    table = []
    for (version, mode, model), by_repeat in sorted({**s2, **s3}.items()):
        stats = suite_stats(by_repeat, n_tasks)
        if stats["repeats"]:
            exp = "exp3" if mode == "llm_only" else "exp2"
            table.append({"experiment": exp, "version": version, "mode": mode, "model": model, **stats})
    print("exp2 / exp3")
    write_csv("exp2_exp3_suites.csv", table)
    stat = {(r["version"], r["mode"], r["model"]): r for r in table}

    def get(version, mode, model, key):
        r = stat.get((version, mode, model))
        return r[key] if r else float("nan")

    groups = [VERSION_LABEL[v] for v in VERSIONS]
    exp2_series = [("playwright", "-"), ("healflow_first", OPUS), ("healflow_patched", OPUS)]

    # 2a — success rate
    fig, ax = plt.subplots(figsize=(8, 4.2))
    grouped_bars(
        ax, groups, [MODE_LABEL[m] for m, _ in exp2_series],
        [[get(v, m, mo, "success_rate_mean") * 100 for v in VERSIONS] for m, mo in exp2_series],
        fmt="{:.0f}%",
    )  # fmt: skip
    ax.set_ylim(0, 115)
    ax.yaxis.set_major_formatter(PercentFormatter())
    ax.set_ylabel(f"Tasks completed ({n_tasks} tasks)")
    ax.set_title("Task success rate by site version", loc="left", fontsize=12, color=INK)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=9)
    save(fig, "exp2_success_rate")

    # 2b — suite latency
    fig, ax = plt.subplots(figsize=(8, 4.2))
    grouped_bars(
        ax, groups, [MODE_LABEL[m] for m, _ in exp2_series],
        [[get(v, m, mo, "suite_seconds_mean") for v in VERSIONS] for m, mo in exp2_series],
        [[get(v, m, mo, "suite_seconds_sd") for v in VERSIONS] for m, mo in exp2_series],
        fmt="{:.1f} s",
    )  # fmt: skip
    ax.set_ylabel(f"Wall time for all {n_tasks} tasks (s)")
    ax.set_title(
        "Run time: healing costs time once; Auto-Patch brings it back", loc="left", fontsize=12, color=INK
    )
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=9)
    save(fig, "exp2_latency")

    # 3a/3b — cost and latency: LLM-only vs HealFlow
    exp3_series = [
        ("llm_only", OPUS, "LLM-only agent (Opus 5.5)"),
        ("llm_only", HAIKU, "LLM-only agent (Haiku 5.5)"),
        ("healflow_first", OPUS, "HealFlow, first run (Opus 5.5)"),
        ("healflow_patched", OPUS, "HealFlow, after Auto-Patch"),
    ]
    present = [s for s in exp3_series if any((v, s[0], s[1]) in stat for v in VERSIONS)]
    for key, sd_key, ylabel, title, fmt, name in (
        ("cost_usd_mean", "cost_usd_sd", f"Claude API cost for all {n_tasks} tasks (USD)",
         "API cost per suite run", "${:.3f}", "exp3_cost"),
        ("suite_seconds_mean", "suite_seconds_sd", f"Wall time for all {n_tasks} tasks (s)",
         "Run time per suite run", "{:.0f} s", "exp3_latency"),
    ):  # fmt: skip
        fig, ax = plt.subplots(figsize=(8.6, 4.4))
        grouped_bars(
            ax, groups, [s[2] for s in present],
            [[get(v, m, mo, key) for v in VERSIONS] for m, mo, _ in present],
            [[get(v, m, mo, sd_key) for v in VERSIONS] for m, mo, _ in present],
            fmt=fmt,
        )  # fmt: skip
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left", fontsize=12, color=INK)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=9)
        save(fig, name)

    # 3c — does the cheaper model ground as well? (healing success, Opus vs Haiku)
    model_rows = [
        (f"{MODE_LABEL[m].split(',')[0]} · {VERSION_LABEL[v].split(' ')[0]}", m, v)
        for m, vs in (("healflow_first", ("v2", "v3")), ("llm_only", VERSIONS))
        for v in vs
    ]
    if any((v, m, HAIKU) in stat for _, m, v in model_rows):
        fig, ax = plt.subplots(figsize=(8.6, 4))
        grouped_bars(
            ax, [label for label, _, _ in model_rows], ["Opus 5.5", "Haiku 5.5"],
            [[get(v, m, mo, "success_rate_mean") * 100 for _, m, v in model_rows] for mo in (OPUS, HAIKU)],
            fmt="{:.0f}%",
        )  # fmt: skip
        ax.set_ylim(0, 115)
        ax.yaxis.set_major_formatter(PercentFormatter())
        ax.set_ylabel(f"Tasks completed ({n_tasks} tasks)")
        ax.set_title("Grounding accuracy by model", loc="left", fontsize=12, color=INK)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, fontsize=9)
        save(fig, "exp3_model_accuracy")


if __name__ == "__main__":
    exp1()
    exp2_and_3()
