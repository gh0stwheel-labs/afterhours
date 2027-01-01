"""Generate a two-panel GitHub figure from the public aggregate counts."""

import json
from pathlib import Path

from .population_report import RESULT


def render(report):
    ink, muted, fixed, rsi, rule = "#102e3a", "#48616c", "#ab5026", "#007465", "#d8e3e1"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 532" font-family="system-ui,sans-serif">',
        '<rect width="1080" height="532" rx="16" fill="#f8faf7"/>',
    ]

    def label(x, y, value, size=16, color=ink, align="start", weight=500):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{align}" font-weight="{weight}">{value}</text>'
        )

    def line(x, y, x2, y2, color=rule, width=1):
        parts.append(f'<path d="M{x} {y}L{x2} {y2}" stroke="{color}" stroke-width="{width}"/>')

    label(34, 40, "AFTERHOURS    /    QWEN3 4B     •     10 PAIRED SEEDS", 15, rsi, weight=750)
    label(34, 88, "Mean first-action accuracy", 25, weight=700)
    label(34, 118, "Shading shows ±1 sample SD across seeds", 16, muted)
    label(628, 88, "Final difference by seed", 25, weight=700)
    label(628, 118, "RSI minus Fixed   ·   correct out of 48", 16, muted)
    line(590, 64, 590, 490)

    def x(i):
        return 97 + 110 * i

    def y(p):
        return 435 - (p - 20) * 4.4

    for pct in range(20, 81, 10):
        label(78, y(pct) + 5, f"{pct}%", 15, muted, "end")
        line(90, y(pct), 550, y(pct))
    for i in range(5):
        label(x(i), 461, i * 5, 16, muted, "middle")
    label(317, 500, "Generation", 16, muted, "middle")
    for j, (arm, name, color) in enumerate([("fixed", "Fixed", fixed), ("rsi", "RSI", rsi)]):
        series = report["stats"]["arms"][arm]["checkpoints"]
        label(97 + j * 202, 150, f"{name}   {series[-1]['mean_pct']:.2f}%", 17, color, weight=750)
        band = " ".join(
            f"{x(i)},{y(s['mean_pct'] + sign * s['sd_pp']):.3f}"
            for sign in (1, -1)
            for i, s in list(enumerate(series))[::sign]
        )
        parts.append(f'<polygon points="{band}" fill="{color}" opacity=".12"/>')
        values = " ".join(f"{x(i)},{y(s['mean_pct']):.3f}" for i, s in enumerate(series))
        parts.append(f'<polyline points="{values}" fill="none" stroke="{color}" stroke-width="3"/>')
        for i, s in enumerate(series):
            h = y(s["mean_pct"])
            if j:
                parts.append(
                    f'<circle cx="{x(i)}" cy="{h}" r="4.5" fill="{color}" stroke="white"/>'
                )
            else:
                parts.append(
                    f'<rect x="{x(i) - 6}" y="{h - 6}" width="12" height="12" fill="{color}"/>'
                )
    for i, run in enumerate(report["runs"]):
        h = 157 + 31 * i
        f = run["correct"]["20"]
        d = f["rsi"] - f["fixed"]
        color = rsi if d > 0 else fixed if d < 0 else muted
        label(681, h + 6, run["seed"], 16, ink, "end")
        line(714, h, 1030, h)
        line(813, h, 813 + d * 18, h, color, 13)
        label(
            813 + d * 18 + (10 if d >= 0 else -10),
            h + 6,
            f"{d:+d}" if d else "0",
            16,
            color,
            "start" if d >= 0 else "end",
            700,
        )
    line(813, 140, 813, 451, muted)
    pair = report["stats"]["paired"]
    label(
        628,
        500,
        f"RSI    {pair['wins']} wins    /    {pair['ties']} tie    /    {pair['losses']} losses",
        17,
        ink,
        weight=700,
    )
    return "\n".join(parts + ["</svg>"]) + "\n"


if __name__ == "__main__":
    Path("site/population.svg").write_text(render(json.loads(RESULT.read_text())))
