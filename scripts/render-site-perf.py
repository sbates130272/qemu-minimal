#!/usr/bin/env python3
"""Render qemu-minimal performance history and trend pages for GitHub Pages."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

METRICS = (
    {
        "key": "gemm",
        "label": "rocjitsu GEMM",
        "badge_file": "badge-gemm.json",
        "source": ("rocjitsu", "badge-gemm.json"),
        "base_unit": "FLOP/s",
        "higher_is_better": True,
    },
    {
        "key": "hipfile",
        "label": "rocjitsu hipFile",
        "badge_file": "badge-hipfile.json",
        "source": ("rocjitsu", "badge-hipfile.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    {
        "key": "hipfile-fio",
        "label": "hipFile fio",
        "badge_file": "badge-hipfile-fio.json",
        "source": ("hipfile-fio", "badge-hipfile-fio.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    {
        "key": "ernic-p4-bw",
        "label": "ernic P4 FP8 BW",
        "badge_file": "badge-ernic-p4-bw.json",
        "source": ("ernic", "badge-ernic-p4-bw.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    {
        "key": "sdxi-bw",
        "label": "SDXI copy BW",
        "badge_file": "badge-sdxi-bw.json",
        "source": ("helios", "badge-sdxi-bw.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    # The storage flavor's rates, from scripts/storage-report.py: a small
    # write and read back timed together, once a run.
    {
        "key": "storage-nic-nvmeof",
        "label": "NVMe-oF in NIC",
        "badge_file": "badge-storage-nic-nvmeof.json",
        "source": ("storage", "badge-storage-nic-nvmeof.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    {
        "key": "storage-nvmeof",
        "label": "NVMe-oF RDMA",
        "badge_file": "badge-storage-nvmeof.json",
        "source": ("storage", "badge-storage-nvmeof.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    {
        "key": "storage-nfs",
        "label": "NFS RDMA",
        "badge_file": "badge-storage-nfs.json",
        "source": ("storage", "badge-storage-nfs.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    {
        "key": "storage-hipfile-nvmeof",
        "label": "hipFile NVMe-oF",
        "badge_file": "badge-storage-hipfile-nvmeof.json",
        "source": ("storage", "badge-storage-hipfile-nvmeof.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
    {
        "key": "storage-hipfile-nfs",
        "label": "hipFile NFS RDMA",
        "badge_file": "badge-storage-hipfile-nfs.json",
        "source": ("storage", "badge-storage-hipfile-nfs.json"),
        "base_unit": "B/s",
        "higher_is_better": True,
    },
)

# Changes to what a metric measures, newest first. The date is the day the
# change was made; the chart steps at the first daily run after it reached
# main. That step is the change and not a regression or a win in the code
# under test.
NOTES = (
    ("2026-12-17", "all",
     "The guests are the image baked from the 4.3.0 batesste collection "
     "(`rocm-golden-20261216.g6247b2d`), at the same server pins."),
    ("2026-12-15", "all",
     "The guests are the first image baked at the new server pins "
     "(`rocm-golden-20261215.g22926c9`): rocm-ernic `2bf1d19` and SDXI "
     "`fc99487` drivers, on the mainline 7.2.6 kernel."),
    ("2026-12-11", "all",
     "Every stack and workflow moved to the batesste-ci-images set "
     "`20261209.gf1eefd7`: the peer-mmio QEMU in place of the fork, and "
     "new NIC, GPU, SDXI and SPDK servers. That QEMU has no NVMe "
     "`vram-dev`, so `<vm-nvme-vram>` is off; hipFile's direct path is "
     "fast without it there."),
    ("2026-11-18", "hipFile fio",
     "fio is built from the 3.43 release, the first with the libhipfile "
     "engine, where it was a master commit between 3.42 and 3.43. It is "
     "still built in the guest before the run: no published golden image "
     "carries it yet. One baked after this change has it under "
     "`/opt/fio-hipfile`, and the build is then skipped."),
    ("2026-11-18", "rocjitsu hipFile, hipFile fio",
     "The stack's NVMe is pointed at the guest's GPU BAR "
     "(`<vm-nvme-vram>`), so hipFile's direct path maps GPU memory, where "
     "it most likely went through QEMU's 4 KiB bounce buffer before "
     "(inferred, not profiled). Measured by hand before the change: 11 to "
     "13 MB/s without; 831 and 959 MB/s with, one run each."),
    ("2026-11-18", "all",
     "Every stack and workflow moved from stock QEMU to the fork QEMU and "
     "the ernic server built against its libvfio-user."),
)

PREFIX_SCALE = {
    "": 1.0,
    "k": 1e3,
    "M": 1e6,
    "G": 1e9,
    "T": 1e12,
}

# Health, not branding. These used to be the AMD/NVIDIA/Intel brand colours,
# which meant GEMM rendered red on its best day and none of the three ever
# changed -- the colour carried no information at all. Now the right-hand half
# of each badge encodes the latest reading against a rolling baseline.
#
# The dead band is deliberately wide. These benchmarks run against an emulated
# GPU over vfio-user and swing hard between runs; a strict "below baseline is
# red" rule would spend most of its life red for reasons that have nothing to
# do with a regression. 95%/80% keeps ordinary jitter green while still
# catching the real collapses, e.g. hipFile fio falling from 81 MB/s to
# 11 MB/s over three publishes.
REGRESSION_WARN_RATIO = 0.95
REGRESSION_FAIL_RATIO = 0.80

# Number of prior readings averaged into the baseline.
BASELINE_WINDOW = 5

COLOR_OK = "brightgreen"
COLOR_WARN = "yellow"
COLOR_REGRESSED = "red"
# Distinguishable from both: a value with nothing to compare it against is not
# a pass, and colouring it green would claim a verdict that has not been made.
COLOR_NO_BASELINE = "blue"
COLOR_MISSING = "lightgrey"

CHART_COLORS = {
    "gemm": "#d94b52",
    "hipfile": "#198754",
    "hipfile-fio": "#0d6efd",
    "ernic-p4-bw": "#ed6b21",
    "sdxi-bw": "#0071C5",
    "storage-nic-nvmeof": "#6f42c1",
    "storage-nvmeof": "#20a39e",
    "storage-nfs": "#b5651d",
    "storage-hipfile-nvmeof": "#d63384",
    "storage-hipfile-nfs": "#5c7cfa",
}

BADGE_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([kMGT]?)([A-Za-z/]+)$")
RECORD_TIME_FMT = "%Y-%m-%d %H:%M UTC"
# Readings in a sparkline, and rows in a group's table of recent publishes.
SPARK_READINGS = 20
RECENT_RUNS = 10


@dataclass
class MetricValue:
    key: str
    label: str
    display: str
    value: float
    base_unit: str


def load_json(path: Path) -> Dict:
    return json.loads(path.read_text())


def dump_json(path: Path, data: Dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def scale_value(value: float, base_unit: str) -> str:
    """Format a base-unit float back into an SI-prefixed display string.

    The inverse of parse_metric, so a computed baseline renders in the same
    shape as the measured values it is derived from ("823 kFLOP/s"), rather
    than as a bare float nobody can compare by eye. Mirrors scale_metric() in
    scripts/generate-vm-report.sh, including its %.3g.
    """
    for prefix in ("T", "G", "M", "k"):
        scale = PREFIX_SCALE[prefix]
        if abs(value) >= scale:
            return f"{value / scale:.3g} {prefix}{base_unit}"
    return f"{value:.3g} {base_unit}"


def parse_metric(meta: Dict, badge: Dict) -> Optional[MetricValue]:
    message = (badge.get("message") or "").strip()
    match = BADGE_RE.match(message)
    if not match:
        return None
    value = float(match.group(1)) * PREFIX_SCALE[match.group(2)]
    unit = match.group(3)
    if unit != meta["base_unit"]:
        return None
    return MetricValue(
        key=meta["key"],
        label=meta["label"],
        display=message,
        value=value,
        base_unit=unit,
    )


def load_history(path: Optional[Path]) -> List[Dict]:
    if path is None or not path.exists():
        return []
    rows: List[Dict] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def build_record(input_dir: Path) -> Optional[Dict]:
    """One history row from the badge JSON the benchmark jobs uploaded.

    input_dir holds one subdirectory per artifact, named by METRICS' source.
    """
    metrics: Dict[str, Dict] = {}
    for meta in METRICS:
        badge_path = input_dir / meta["source"][0] / meta["source"][1]
        if not badge_path.exists():
            continue
        metric = parse_metric(meta, load_json(badge_path))
        if metric is None:
            continue
        metrics[metric.key] = {
            "label": metric.label,
            "display": metric.display,
            "value": metric.value,
            "base_unit": metric.base_unit,
        }
    if not metrics:
        return None

    now = datetime.now(timezone.utc).strftime(RECORD_TIME_FMT)
    sha = os.environ.get("GITHUB_SHA", "")
    return {
        "generated": now,
        "sha": sha[:8] if sha else "unknown",
        "metrics": metrics,
    }


def same_record(a: Dict, b: Dict) -> bool:
    return a.get("sha") == b.get("sha") and a.get("metrics") == b.get("metrics")


def append_history(history: List[Dict], record: Optional[Dict]) -> List[Dict]:
    if record is None:
        return history
    if history and same_record(history[-1], record):
        return history
    return history + [record]


def distinct_values(history: List[Dict], key: str) -> List[float]:
    """Readings for one metric, with consecutive repeats collapsed.

    A row in the history is one *publish*, not one benchmark run: a publish
    re-records every artifact it finds, including ones no job refreshed. Five rows can therefore be one measurement republished
    five times, and averaging them verbatim would weight a wedged value by
    however many unrelated publishes happened to fire while it was stuck.
    Collapsing consecutive repeats makes the window mean "the last N readings
    that actually changed", which is what a baseline is supposed to be.

    Rows where the metric is absent are skipped rather than read as zero --
    a dropped metric is a gap in the series, not a reading of nothing.
    """
    values: List[float] = []
    for row in history:
        metric = row.get("metrics", {}).get(key)
        if not metric:
            continue
        value = metric.get("value")
        if value is None:
            continue
        if values and math.isclose(values[-1], value):
            continue
        values.append(float(value))
    return values


def baseline_for(history: List[Dict], key: str) -> Optional[float]:
    """Mean of the BASELINE_WINDOW distinct readings before the latest one."""
    values = distinct_values(history, key)
    if len(values) < 2:
        return None
    window = values[-(BASELINE_WINDOW + 1):-1]
    if not window:
        return None
    return sum(window) / len(window)


def health(value: float, baseline: Optional[float], higher_is_better: bool) -> Dict:
    """Colour and delta for one reading against its baseline."""
    if baseline is None or baseline == 0:
        return {"color": COLOR_NO_BASELINE, "delta": None, "ratio": None}
    # Normalise so that ratio >= 1 always means "at least as good", whichever
    # direction the metric improves in. Only higher_is_better metrics exist
    # today, but the flag is declared on every entry in METRICS and silently
    # ignoring it here is exactly how the next lower-is-better metric would get
    # its colour backwards.
    ratio = value / baseline if higher_is_better else baseline / value
    if ratio >= REGRESSION_WARN_RATIO:
        color = COLOR_OK
    elif ratio >= REGRESSION_FAIL_RATIO:
        color = COLOR_WARN
    else:
        color = COLOR_REGRESSED
    return {"color": color, "delta": (ratio - 1.0) * 100.0, "ratio": ratio}


def write_badges(perf_dir: Path, history: List[Dict]) -> None:
    latest = history[-1] if history else {"metrics": {}}
    for meta in METRICS:
        metric = latest.get("metrics", {}).get(meta["key"])
        if not metric:
            dump_json(
                perf_dir / meta["badge_file"],
                {
                    "schemaVersion": 1,
                    "label": meta["label"],
                    "message": "n/a",
                    "color": COLOR_MISSING,
                },
            )
            continue
        state = health(
            float(metric["value"]),
            baseline_for(history, meta["key"]),
            meta["higher_is_better"],
        )
        message = metric["display"]
        if state["delta"] is not None:
            message = f"{message} ({state['delta']:+.0f}%)"
        dump_json(
            perf_dir / meta["badge_file"],
            {
                "schemaVersion": 1,
                "label": meta["label"],
                "message": message,
                "color": state["color"],
            },
        )


# How the page groups the metrics: one tab each, in this order. Every metric
# is in exactly one group; a test holds that.
GROUPS = (
    ("GPU and hipFile", ("gemm", "hipfile", "hipfile-fio")),
    ("NIC and SDXI", ("ernic-p4-bw", "sdxi-bw")),
    ("Storage", ("storage-nic-nvmeof", "storage-nvmeof", "storage-nfs",
                 "storage-hipfile-nvmeof", "storage-hipfile-nfs")),
)

# Text and rules in a mid grey that reads on a light and on a dark page: the
# charts are images, so they cannot follow the site's own palette.
CHART_INK = "#7a8594"
CHART_RULE = "#7a859455"


def metric_meta(key: str) -> Dict:
    return next(meta for meta in METRICS if meta["key"] == key)


def _when(row: Dict) -> Optional[datetime]:
    try:
        return datetime.strptime(row.get("generated", ""), RECORD_TIME_FMT)
    except ValueError:
        return None


def readings(history: List[Dict], key: str) -> List[Dict]:
    """One metric's readings with consecutive repeats collapsed, oldest first.

    The same collapsing as distinct_values(), for the same reason: a row is a
    publish, and a publish re-records numbers no job refreshed. Each reading
    keeps the time and commit of the publish that first carried it.
    """
    out: List[Dict] = []
    for row in history:
        metric = row.get("metrics", {}).get(key)
        if not metric or metric.get("value") is None:
            continue
        value = float(metric["value"])
        if out and math.isclose(out[-1]["value"], value):
            continue
        out.append({"value": value, "display": metric.get("display", ""),
                    "when": _when(row), "sha": row.get("sha", "?")})
    return out


def _positions(series: List[Dict]) -> List[float]:
    """Each reading's place from 0 (oldest) to 1 (newest), by time.

    By order when a reading has no usable time or they are all at one time.
    """
    times = [r["when"] for r in series]
    if len(series) < 2:
        return [0.5] * len(series)
    if any(t is None for t in times) or times[0] == times[-1]:
        return [i / (len(series) - 1) for i in range(len(series))]
    span = (times[-1] - times[0]).total_seconds()
    return [(t - times[0]).total_seconds() / span for t in times]


def _scale(values: List[float]):
    """The range a sparkline covers: the readings' own, widened if flat."""
    low, high = min(values), max(values)
    if math.isclose(low, high):
        pad = abs(high) * 0.05 or 1.0
        low, high = low - pad, high + pad
    return low, high


def _chart_scale(values: List[float]):
    """The range a chart covers: from zero, with a little room above.

    From zero because these are rates: an axis that starts at the smallest
    reading draws ordinary run-to-run swing as a collapse.
    """
    high = max(max(values), 0.0)
    return 0.0, (high * 1.08) or 1.0


def _polyline(series: List[Dict], left: float, top: float, width: float,
              height: float, low: float, high: float) -> List[tuple]:
    return [(left + width * x, top + height * (1 - (r["value"] - low) / (high - low)))
            for x, r in zip(_positions(series), series)]


def notes_for(meta: Dict) -> List[tuple]:
    return [(date, text) for date, what, text in NOTES
            if what == "all" or meta["label"] in [w.strip() for w in what.split(",")]]


def chart_svg(meta: Dict, history: List[Dict]) -> Optional[str]:
    series = readings(history, meta["key"])
    if not series:
        return None
    width, height = 560, 250
    left, right, top, bottom = 92, 16, 46, 34
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [r["value"] for r in series]
    low, high = _chart_scale(values)
    points = _polyline(series, left, top, plot_w, plot_h, low, high)
    color = CHART_COLORS[meta["key"]]
    unit = meta["base_unit"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="100%" role="img" aria-label="{meta["label"]} trend">',
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" '
        f'fill="none" stroke="{CHART_RULE}"/>',
        f'<text x="16" y="26" fill="{color}" font-family="system-ui,sans-serif" '
        f'font-size="15" font-weight="700">{meta["label"]}</text>',
        f'<text x="{width - 16}" y="26" text-anchor="end" fill="{CHART_INK}" '
        f'font-family="system-ui,sans-serif" font-size="13" font-weight="600">'
        f'latest {series[-1]["display"]}</text>',
    ]
    # Three rules with their values: the range the readings cover.
    for frac in (0.0, 0.5, 1.0):
        value = max(values) * frac
        y = top + plot_h * (1 - (value - low) / (high - low))
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
                     f'stroke="{CHART_RULE}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" fill="{CHART_INK}" '
                     f'font-family="system-ui,sans-serif" font-size="11">'
                     f'{scale_value(value, unit) if value else "0"}</text>')
    # The baseline the latest reading is judged against.
    baseline = baseline_for(history, meta["key"])
    if baseline is not None and low <= baseline <= high:
        y = top + plot_h * (1 - (baseline - low) / (high - low))
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
                     f'stroke="{color}" stroke-width="1" stroke-dasharray="5 4" opacity="0.6"/>')
    # A dotted rule where what the metric measures changed.
    times = [r["when"] for r in series]
    if len(series) > 1 and all(times) and times[0] != times[-1]:
        span = (times[-1] - times[0]).total_seconds()
        for date, _ in notes_for(meta):
            at = datetime.strptime(date, "%Y-%m-%d")
            if times[0] < at < times[-1]:
                x = left + plot_w * (at - times[0]).total_seconds() / span
                parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" '
                             f'stroke="{CHART_INK}" stroke-width="1" stroke-dasharray="2 3"/>')
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    if len(points) > 1:
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" '
                     f'stroke-linejoin="round" stroke-linecap="round" points="{path}"/>')
    if len(points) <= 40:
        parts += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5" fill="{color}"/>' for x, y in points[:-1]]
    x, y = points[-1]
    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{color}"/>')
    first = times[0].strftime("%Y-%m-%d") if times[0] else series[0]["sha"]
    last = times[-1].strftime("%Y-%m-%d") if times[-1] else series[-1]["sha"]
    foot = height - 12
    parts.append(f'<text x="{left}" y="{foot}" fill="{CHART_INK}" font-family="system-ui,sans-serif" '
                 f'font-size="11">{first}</text>')
    parts.append(f'<text x="{left + plot_w / 2:.0f}" y="{foot}" text-anchor="middle" fill="{CHART_INK}" '
                 f'font-family="system-ui,sans-serif" font-size="11">{len(series)} readings</text>')
    parts.append(f'<text x="{width - right}" y="{foot}" text-anchor="end" fill="{CHART_INK}" '
                 f'font-family="system-ui,sans-serif" font-size="11">{last}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def spark_svg(meta: Dict, history: List[Dict]) -> Optional[str]:
    """A word-sized trend of the last readings, for the summary table."""
    series = readings(history, meta["key"])[-SPARK_READINGS:]
    if not series:
        return None
    width, height, pad = 120, 28, 4
    low, high = _scale([r["value"] for r in series])
    # By order, not by time: a sparkline is the shape of the last readings.
    step = (width - 2 * pad) / max(len(series) - 1, 1)
    points = [(pad + step * i if len(series) > 1 else width / 2,
               pad + (height - 2 * pad) * (1 - (r["value"] - low) / (high - low)))
              for i, r in enumerate(series)]
    color = CHART_COLORS[meta["key"]]
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    x, y = points[-1]
    line = (f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" '
            f'points="{path}"/>' if len(points) > 1 else "")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img" aria-label="{meta["label"]} recent trend">'
            f'{line}<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/></svg>\n')


def write_chart(perf_dir: Path, meta: Dict, history: List[Dict]) -> bool:
    svg = chart_svg(meta, history)
    if svg is None:
        return False
    (perf_dir / f"chart-{meta['key']}.svg").write_text(svg)
    (perf_dir / f"spark-{meta['key']}.svg").write_text(spark_svg(meta, history))
    return True


def write_history(history_path: Path, history: List[Dict]) -> None:
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text("".join(json.dumps(row) + "\n" for row in history))


BADGE_URL = (
    "https://img.shields.io/endpoint?url="
    "https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2F"
)


def notes_rows() -> str:
    return "\n".join(f"| {date} | {what} | {text} |" for date, what, text in NOTES)


VERDICTS = {
    COLOR_OK: ("ok", "within tolerance"),
    COLOR_WARN: ("watch", "watch"),
    COLOR_REGRESSED: ("regressed", "regressed"),
}


def verdict_for(meta: Dict, history: List[Dict]):
    """(css class, words, baseline display) for a metric's latest reading."""
    metric = (history[-1].get("metrics", {}) if history else {}).get(meta["key"])
    if not metric:
        return "missing", "no data", "-"
    baseline = baseline_for(history, meta["key"])
    state = health(float(metric["value"]), baseline, meta["higher_is_better"])
    if baseline is None:
        return "new", "no baseline yet", "-"
    css, words = VERDICTS[state["color"]]
    return css, f"{words} ({state['delta']:+.0f}%)", scale_value(baseline, meta["base_unit"])


def summary_table(history: List[Dict], charted: set) -> str:
    latest = history[-1].get("metrics", {}) if history else {}
    lines = ["| Metric | Last Readings | Latest | Baseline | Verdict |",
             "| --- | --- | --- | --- | --- |"]
    for group, keys in GROUPS:
        lines.append(f"| **{group}** | | | | |")
        for key in keys:
            meta = metric_meta(key)
            css, words, baseline = verdict_for(meta, history)
            spark = (f'![{meta["label"]} recent trend](spark-{key}.svg)'
                     if key in charted else "")
            value = latest.get(key, {}).get("display", "n/a")
            lines.append(f'| {meta["label"]} | {spark} | {value} | {baseline} | '
                         f'<span class="perf-verdict perf-{css}">{words}</span> |')
    return "\n".join(lines)


def recent_rows(history: List[Dict], keys: tuple, limit: int = RECENT_RUNS) -> str:
    """The last publishes at which one of these metrics changed, newest first."""
    rows, previous = [], None
    for row in history:
        metrics = row.get("metrics", {})
        now = tuple(metrics.get(key, {}).get("display") for key in keys)
        if not any(now) or now == previous:
            continue
        previous = now
        rows.append("| " + " | ".join(
            [f'`{row.get("sha", "?")}`', row.get("generated", "unknown")]
            + [value or "n/a" for value in now]) + " |")
    if not rows:
        return "| No retained runs yet | - |" + " - |" * len(keys)
    return "\n".join(reversed(rows[-limit:]))


def _indent(text: str) -> str:
    return "\n".join(("    " + line) if line else "" for line in text.splitlines())


def group_tabs(history: List[Dict], charted: set) -> str:
    tabs = []
    for group, keys in GROUPS:
        shown = [key for key in keys if key in charted]
        charts = "\n".join(
            f'<img src="chart-{key}.svg" alt="{metric_meta(key)["label"]} trend" loading="lazy">'
            for key in shown)
        head = ("| Commit | Published | "
                + " | ".join(metric_meta(key)["label"] for key in keys)
                + " |\n|" + " --- |" * (len(keys) + 2))
        body = "\n\n".join([
            (f'<div class="perf-grid">\n{charts}\n</div>' if shown
             else "No retained readings yet."),
            f"The last {RECENT_RUNS} publishes at which one of these changed, newest first:",
            f"{head}\n{recent_rows(history, keys)}",
        ])
        tabs.append(f'=== "{group}"\n\n{_indent(body)}')
    return "\n\n".join(tabs)


def write_perf_page(site_dir: Path, history: List[Dict]) -> None:
    perf_dir = site_dir / "perf"
    perf_dir.mkdir(parents=True, exist_ok=True)
    charted = {meta["key"] for meta in METRICS if write_chart(perf_dir, meta, history)}
    latest = history[-1] if history else None
    latest_generated = latest.get("generated", "unknown") if latest else "unknown"
    latest_sha = latest.get("sha", "unknown") if latest else "unknown"
    badges = "\n".join(
        f"![{meta['label']}]({BADGE_URL}{meta['badge_file']})" for meta in METRICS
    )
    body = f"""---
title: Performance Trends
---

The numbers the benchmark lanes measure, kept as a history on `gh-pages` and
redrawn at every publish. Last published from `{latest_sha}` at
**{latest_generated}**.

## Latest

{summary_table(history, charted)}

??? info "How the Verdict is Worked Out"

    Each latest reading is compared against the mean of the previous
    {BASELINE_WINDOW} *distinct* readings. Consecutive republishes of an
    unchanged number are collapsed first, because a publish re-records every
    artifact it finds, including ones no job refreshed. A reading is within
    tolerance at or above {REGRESSION_WARN_RATIO:.0%} of that baseline, a
    watch down to {REGRESSION_FAIL_RATIO:.0%}, and regressed below it; "no
    baseline yet" means there is not a second distinct reading to compare
    against. The band is wide on purpose: these benchmarks run against an
    emulated GPU over vfio-user and swing hard between runs.

    The badges carry the same verdict as their colour:

{_indent(badges)}

## Trends

Every distinct reading, by date. The dashed line is the baseline the latest
reading is judged against; a dotted vertical rule is a change to what the
metric measures, listed below.

{group_tabs(history, charted)}

## Changes to What is Measured

A step in a chart on or after one of these dates, at the first daily run
after the change reached main, is the change named here.

| Date | Metrics | Change |
| --- | --- | --- |
{notes_rows()}

The whole history is in [history.jsonl](history.jsonl), one line a publish.
"""
    (perf_dir / "index.md").write_text(body)


def main() -> None:
    parser = argparse.ArgumentParser()
    # Where the benchmark artifacts were unpacked, one subdirectory each.
    # Separate from --site-dir so the raw inputs are never published.
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--site-dir", required=True, type=Path)
    parser.add_argument("--history-in", type=Path)
    parser.add_argument("--history-out", required=True, type=Path)
    args = parser.parse_args()

    history = load_history(args.history_in)
    history = append_history(history, build_record(args.input_dir))
    write_history(args.history_out, history)

    write_badges(args.site_dir / "perf", history)
    write_perf_page(args.site_dir, history)


if __name__ == "__main__":
    main()
