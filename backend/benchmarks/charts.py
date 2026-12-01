"""Aggregate the raw benchmark logs into summary CSVs and charts (PNG + SVG).

Statistics: each repeat runs the whole 10-task suite, so a "suite" figure is
the sum over the 10 tasks within one repeat; charts show the mean over
repeats with the standard deviation as an error bar.

Every chart is rendered twice: Traditional Chinese (`<name>.png`, used by
README.md) and English (`<name>.en.png`, used by README.en.md).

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

# Colour follows the entity in every chart of the report, never its position.
# Orders used side by side were validated (adjacent CVD and normal-vision separation pass).
ENTITY = {
    "playwright": "#257de0",  # blue
    "healflow_first": "#f47230",  # orange
    "healflow_patched": "#00b894",  # aqua
    "llm_only_opus": "#6a4ce2",  # violet
    "llm_only_haiku": "#ee7fac",  # magenta
}

# --------------------------------------------------------------------------- #
# Text, per language
# --------------------------------------------------------------------------- #

TEXT: dict[str, dict[str, str]] = {
    "zh": {
        "v1": "V1 基準版", "v2": "V2 DOM 重構", "v3": "V3 UI 改版",
        "playwright": "傳統 Playwright（不修復）",
        "healflow_first": "HealFlow 首次執行",
        "healflow_patched": "HealFlow，Auto-Patch 後",
        "first_opus": "HealFlow 首次執行（Opus 5.5）",
        "agent_opus": "純 LLM agent（Opus 5.5）",
        "agent_haiku": "純 LLM agent（Haiku 5.5）",
        "healflow_opus": "HealFlow（Opus 5.5）",
        "healflow_haiku": "HealFlow（Haiku 5.5）",
        "short_agent_opus": "LLM agent・Opus", "short_agent_haiku": "LLM agent・Haiku",
        "short_healflow_opus": "HealFlow・Opus", "short_healflow_haiku": "HealFlow・Haiku",
        "sandbox_page": "靶場{page}",
        "page_home": "首頁", "page_cart": "購物車", "page_checkout": "結帳", "page_login": "登入",
        "raw": "Raw HTML", "cleaned": "Cleaned DOM", "axtree": "Distilled AXTree",
        "smaller": "少 {pct}",
        "exp1_x": "每頁 token 數（對數軸，tiktoken o200k_base）",
        "exp1_title": "Context 大小：Raw HTML、Cleaned DOM 與 Distilled AXTree",
        "exp1_sub": "靶場頁面為 V1、V2、V3 平均；公開網站為單次快照（日期見 CSV）。",
        "exp2_success_y": "完成的任務（共 {n} 個）",
        "exp2_success_title": "各網站版本的任務成功率",
        "exp2_latency_y": "完成 {n} 個任務的總耗時（秒）",
        "exp2_latency_title": "修復只多花一次時間，Auto-Patch 後即恢復",
        "exp2_latency_sub": "平均 ± 標準差。失敗的執行在第一個壞掉的步驟就停止，所以較早結束。",
        "failed": "（失敗）",
        "exp3_cost_y": "完成 {n} 個任務的 Claude API 費用（美元）",
        "exp3_cost_title": "每次執行整組任務的 API 費用",
        "exp3_latency_y": "完成 {n} 個任務的總耗時（秒）",
        "exp3_latency_title": "每次執行整組任務的耗時",
        "cum_cost_y": "累積 Claude API 費用（美元，對數軸）",
        "cum_time_y": "累積耗時（分鐘）",
        "cum_x": "改版後重複執行 {n} 任務組的次數",
        "cum_title": "修復只付一次費用；LLM agent 每次執行都要付",
        "cum_sub": "以 V2、V3 實測的每組平均值，對重複執行次數線性外推。",
        "sec": "{v} 秒", "min": "{v} 分鐘",
    },
    "en": {
        "v1": "V1 baseline", "v2": "V2 DOM refactor", "v3": "V3 UI redesign",
        "playwright": "Playwright (no healing)",
        "healflow_first": "HealFlow, first run",
        "healflow_patched": "HealFlow, after Auto-Patch",
        "first_opus": "HealFlow, first run (Opus 5.5)",
        "agent_opus": "LLM-only agent (Opus 5.5)",
        "agent_haiku": "LLM-only agent (Haiku 5.5)",
        "healflow_opus": "HealFlow (Opus 5.5)",
        "healflow_haiku": "HealFlow (Haiku 5.5)",
        "short_agent_opus": "agent, Opus", "short_agent_haiku": "agent, Haiku",
        "short_healflow_opus": "HealFlow, Opus", "short_healflow_haiku": "HealFlow, Haiku",
        "sandbox_page": "Sandbox {page}",
        "page_home": "home", "page_cart": "cart", "page_checkout": "checkout", "page_login": "login",
        "raw": "Raw HTML", "cleaned": "Cleaned DOM", "axtree": "Distilled AXTree",
        "smaller": "{pct} smaller",
        "exp1_x": "Tokens per page (log scale, tiktoken o200k_base)",
        "exp1_title": "Context size: raw HTML vs cleaned DOM vs distilled AXTree",
        "exp1_sub": "Sandbox pages: mean of V1, V2 and V3. Public pages: one snapshot (dates in the CSV).",
        "exp2_success_y": "Tasks completed ({n} tasks)",
        "exp2_success_title": "Task success rate by site version",
        "exp2_latency_y": "Wall time for all {n} tasks (s)",
        "exp2_latency_title": "Run time: healing costs time once; Auto-Patch brings it back",
        "exp2_latency_sub": (
            "Mean ± SD over repeats. A failed run stops at its first broken step, so it ends early."
        ),
        "failed": "(failed)",
        "exp3_cost_y": "Claude API cost for all {n} tasks (USD)",
        "exp3_cost_title": "API cost per suite run",
        "exp3_latency_y": "Wall time for all {n} tasks (s)",
        "exp3_latency_title": "Run time per suite run",
        "cum_cost_y": "Cumulative Claude API cost (USD, log scale)",
        "cum_time_y": "Cumulative wall time (minutes)",
        "cum_x": "Runs of the {n}-task suite after a redesign",
        "cum_title": "Healing is paid once; an LLM agent pays on every run",
        "cum_sub": "Measured per-suite means on V2 and V3, extrapolated linearly over repeated runs.",
        "sec": "{v} s", "min": "{v} min",
    },
}  # fmt: skip

PUBLIC_PAGE = {
    "zh": {
        "Wikipedia (article)": "Wikipedia（條目）",
        "GitHub (repository)": "GitHub（專案頁）",
        "Hacker News (front page)": "Hacker News（首頁）",
    },
    "en": {},
}

LANG = "zh"


def tr(key: str, **kw: object) -> str:
    return TEXT[LANG][key].format(**kw)


# Latin face first; Han falls through to PingFang TC (macOS) or Arial Unicode MS.
plt.rcParams.update(
    {
        "font.family": [
            "Helvetica Neue",
            "PingFang TC",
            "Arial Unicode MS",
            "DejaVu Sans",
        ],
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


def subtitle(ax, text: str) -> None:
    """One line in the secondary ink directly under a left-aligned title."""
    ax.text(0, 1.01, text, transform=ax.transAxes, fontsize=9, color=INK_2, va="bottom")


def save(fig: plt.Figure, name: str) -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    stem = name if LANG == "zh" else f"{name}.en"
    fig.savefig(CHARTS / f"{stem}.png", dpi=200, bbox_inches="tight", facecolor="white")
    fig.savefig(CHARTS / f"{stem}.svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  chart  {stem}.png / .svg")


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
        for g, (x, y, e) in enumerate(zip(xs, ys, err or [0] * len(ys), strict=True)):
            if y == y:  # not NaN
                text = fmt(i, g, y) if callable(fmt) else fmt.format(y)
                ax.annotate(
                    text, (x, y + (e or 0)), xytext=(0, 3), textcoords="offset points",
                    ha="center", va="bottom", fontsize=8, color=INK,
                )  # fmt: skip
    ax.set_xticks(range(len(groups)), groups)
    ax.grid(axis="x", visible=False)


def title(ax, text: str, sub: str | None = None) -> None:
    ax.set_title(text, loc="left", fontsize=12, color=INK, pad=18 if sub else 6)
    if sub:
        subtitle(ax, sub)


# --------------------------------------------------------------------------- #
# Experiment 1
# --------------------------------------------------------------------------- #


def exp1() -> None:
    rows = read(SUMMARY / "exp1_compression.csv")
    if not rows:
        print("exp1: no data (run benchmarks.exp1_compression first)")
        return
    print(f"exp1 [{LANG}]")
    # Sandbox pages: mean over the three versions; public pages as measured.
    pages: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        label = (
            tr("sandbox_page", page=tr(f"page_{r['page']}"))
            if r["source"] == "sandbox"
            else PUBLIC_PAGE[LANG].get(r["page"], r["page"])
        )
        pages[label].append(r)
    labels = list(pages)
    reps = ("raw_html_tokens", "cleaned_dom_tokens", "axtree_tokens")
    names = (tr("raw"), tr("cleaned"), tr("axtree"))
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
            tr("smaller", pct=f"{1 - ax_tok / raw:.0%}"), (ax_tok, y + h), xytext=(4, 0),
            textcoords="offset points", va="center", fontsize=8, color=INK,
        )  # fmt: skip
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(tr("exp1_x"))
    title(ax, tr("exp1_title"), tr("exp1_sub"))
    ax.legend(loc="lower right", fontsize=9)
    save(fig, "exp1_compression")


# --------------------------------------------------------------------------- #
# Experiments 2 and 3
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


def load_stats() -> tuple[dict, int] | None:
    from benchmarks.tasks import TASKS

    n_tasks = len(TASKS)
    exp2 = read(RAW / "exp2_runs.csv")
    exp3 = read(RAW / "exp3_runs.csv")
    if not exp2:
        print("exp2: no data")
        return None
    table = []
    for (version, mode, model), by_repeat in sorted({**suites(exp2), **suites(exp3)}.items()):
        stats = suite_stats(by_repeat, n_tasks)
        if stats["repeats"]:
            exp = "exp3" if mode == "llm_only" else "exp2"
            table.append({"experiment": exp, "version": version, "mode": mode, "model": model, **stats})
    write_csv("exp2_exp3_suites.csv", table)
    return {(r["version"], r["mode"], r["model"]): r for r in table}, n_tasks


def exp2_and_3(stat: dict, n_tasks: int) -> None:
    print(f"exp2 / exp3 [{LANG}]")

    def get(version, mode, model, key):
        r = stat.get((version, mode, model))
        return r[key] if r else float("nan")

    groups = [tr(v) for v in VERSIONS]
    exp2_series = [("playwright", "-"), ("healflow_first", OPUS), ("healflow_patched", OPUS)]

    # 2a — success rate
    fig, ax = plt.subplots(figsize=(8, 4.2))
    grouped_bars(
        ax, groups, [tr(m) for m, _ in exp2_series],
        [[get(v, m, mo, "success_rate_mean") * 100 for v in VERSIONS] for m, mo in exp2_series],
        fmt="{:.0f}%",
        colors=[ENTITY[m] for m, _ in exp2_series],
    )  # fmt: skip
    ax.set_ylim(0, 115)
    ax.yaxis.set_major_formatter(PercentFormatter())
    ax.set_ylabel(tr("exp2_success_y", n=n_tasks))
    title(ax, tr("exp2_success_title"))
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=9)
    save(fig, "exp2_success_rate")

    # 2b — suite latency
    fig, ax = plt.subplots(figsize=(8, 4.2))
    grouped_bars(
        ax, groups, [tr(m) for m, _ in exp2_series],
        [[get(v, m, mo, "suite_seconds_mean") for v in VERSIONS] for m, mo in exp2_series],
        [[get(v, m, mo, "suite_seconds_sd") for v in VERSIONS] for m, mo in exp2_series],
        fmt=lambda i, g, y: (
            tr("sec", v=f"{y:.1f}")
            if get(VERSIONS[g], *exp2_series[i], "success_rate_mean") == 1
            else tr("sec", v=f"{y:.1f}") + "\n" + tr("failed")
        ),
        colors=[ENTITY[m] for m, _ in exp2_series],
    )  # fmt: skip
    ax.set_ylabel(tr("exp2_latency_y", n=n_tasks))
    title(ax, tr("exp2_latency_title"), tr("exp2_latency_sub"))
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=9)
    save(fig, "exp2_latency")

    # 3a/3b — cost and latency: LLM-only vs HealFlow
    exp3_series = [
        ("healflow_first", OPUS, "first_opus", ENTITY["healflow_first"]),
        ("healflow_patched", OPUS, "healflow_patched", ENTITY["healflow_patched"]),
        ("llm_only", OPUS, "agent_opus", ENTITY["llm_only_opus"]),
        ("llm_only", HAIKU, "agent_haiku", ENTITY["llm_only_haiku"]),
    ]
    present = [s for s in exp3_series if any((v, s[0], s[1]) in stat for v in VERSIONS)]
    for key, sd_key, ylabel, ttl, fmt, name in (
        ("cost_usd_mean", "cost_usd_sd", "exp3_cost_y", "exp3_cost_title", lambda i, g, y: f"${y:.3f}",
         "exp3_cost"),
        ("suite_seconds_mean", "suite_seconds_sd", "exp3_latency_y", "exp3_latency_title",
         lambda i, g, y: tr("sec", v=f"{y:.0f}"), "exp3_latency"),
    ):  # fmt: skip
        fig, ax = plt.subplots(figsize=(8.6, 4.4))
        grouped_bars(
            ax, groups, [tr(s[2]) for s in present],
            [[get(v, m, mo, key) for v in VERSIONS] for m, mo, _, _ in present],
            [[get(v, m, mo, sd_key) for v in VERSIONS] for m, mo, _, _ in present],
            fmt=fmt,
            colors=[s[3] for s in present],
        )  # fmt: skip
        ax.set_ylabel(tr(ylabel, n=n_tasks))
        title(ax, tr(ttl))
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=9)
        save(fig, name)

    cumulative(stat, n_tasks)


def end_labels(ax, points: list[tuple[float, float, str]], min_gap_px: float = 13) -> None:
    """Labels at line ends, pushed apart vertically when they would collide; a thin
    leader joins any label that moved back to its point (never stacked blindly)."""
    ax.figure.canvas.draw()
    to_px = ax.transData.transform
    to_data = ax.transData.inverted().transform
    placed = sorted(((to_px((x, y)), x, y, text) for x, y, text in points), key=lambda p: p[0][1])
    ys = [p[0][1] for p in placed]
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + min_gap_px)
    for (orig, x, y, text), label_y in zip(placed, ys, strict=True):
        lx, ly = to_data((orig[0] + 12, label_y))
        if abs(label_y - orig[1]) > 1:
            ax.plot([x, lx], [y, ly], color=AXIS, linewidth=0.8, clip_on=False)
        ax.annotate(text, (lx, ly), xytext=(2, 0), textcoords="offset points", va="center", fontsize=8,
                    color=INK, annotation_clip=False)  # fmt: skip


def cumulative(stat: dict, n_tasks: int, runs: int = 50) -> None:
    """After a redesign, the same suite runs again and again: HealFlow pays to heal once,
    an LLM-only agent pays on every run. Means of V2 and V3, per completed suite."""

    def avg(mode: str, model: str, key: str) -> float:
        vals = [stat[(v, mode, model)][key] for v in ("v2", "v3") if (v, mode, model) in stat]
        return st.mean(vals) if vals else float("nan")

    xs = list(range(1, runs + 1))
    # (approach, model_key, cost series, minutes series)
    lines = []
    for model, mkey in ((OPUS, "opus"), (HAIKU, "haiku")):
        first_c = avg("healflow_first", model, "cost_usd_mean")
        steady_c = avg("healflow_patched", model, "cost_usd_mean")
        first_t = avg("healflow_first", model, "suite_seconds_mean")
        steady_t = avg("healflow_patched", model, "suite_seconds_mean")
        agent_c = avg("llm_only", model, "cost_usd_mean")
        agent_t = avg("llm_only", model, "suite_seconds_mean")
        lines.append(("agent", mkey, [agent_c * n for n in xs], [agent_t * n / 60 for n in xs]))
        lines.append(
            (
                "healflow",
                mkey,
                [first_c + steady_c * (n - 1) for n in xs],
                [(first_t + steady_t * (n - 1)) / 60 for n in xs],
            )
        )
    lines = [ln for ln in lines if ln[2][0] == ln[2][0]]  # drop series without data
    if not lines:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    for ax, idx, ylabel, fmt, log in (
        (axes[0], 2, tr("cum_cost_y"), lambda v: f"${v:,.2f}", True),
        (axes[1], 3, tr("cum_time_y"), lambda v: tr("min", v=f"{v:.0f}"), False),
    ):
        ends = []
        for approach, mkey, *series in lines:
            ys = series[idx - 2]
            color = ENTITY["healflow_first"] if approach == "healflow" else ENTITY["llm_only_opus"]
            style = "--" if mkey == "haiku" else "-"
            ax.plot(
                xs, ys, color=color, linewidth=2, linestyle=style, solid_capstyle="round",
                label=tr(f"{approach}_{mkey}"),
            )  # fmt: skip
            ax.plot(
                xs[-1], ys[-1], "o", color=color, markersize=5, markeredgecolor="white", markeredgewidth=1.5
            )
            ends.append((xs[-1], ys[-1], f"{fmt(ys[-1])}  {tr(f'short_{approach}_{mkey}')}"))
        ax.set_xlabel(tr("cum_x", n=n_tasks))
        ax.set_ylabel(ylabel)
        ax.set_xlim(0, runs)
        if log:
            ax.set_yscale("log")
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:,.2f}" if v < 1 else f"${v:,.0f}"))
        else:
            ax.set_ylim(bottom=0)
        end_labels(ax, ends)
    title(axes[0], tr("cum_title"), tr("cum_sub"))
    fig.legend(
        *axes[0].get_legend_handles_labels(),
        loc="lower center",
        bbox_to_anchor=(0.5, -0.06),
        ncol=4,
        fontsize=9,
    )
    fig.tight_layout(w_pad=10)
    save(fig, "exp3_cumulative")


if __name__ == "__main__":
    loaded = load_stats()
    for LANG in ("zh", "en"):  # noqa: B007 — read by tr() and save()
        exp1()
        if loaded:
            exp2_and_3(*loaded)
