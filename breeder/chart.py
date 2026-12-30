"""Render exact counts from a complete report without external packages."""

import json
import sys
from pathlib import Path


def render(report):
    if report["stage"] != "complete":
        raise ValueError("unfinished run")
    history = report["history"]
    count = report["rounds"]
    values = {a: [row["test"]["correct"] for row in history[a]] for a in ("fixed", "rsi")}
    base = values["fixed"][0]
    values["baseline"] = [base] * (count + 1)
    labels = {
        "baseline": ("Baseline", "#5374ad"),
        "fixed": ("Fixed Improver", "#b45522"),
        "rsi": ("RSI", "#007969"),
    }
    if values["rsi"][0] != base or any(len(v) != count + 1 for v in values.values()):
        raise ValueError("inconsistent histories")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 600" font-family="system-ui,sans-serif" fill="#193640">',
        '<rect width="940" height="600" rx="24" fill="#fafaf6"/>',
    ]

    def label(x, y, text, size=16, weight=500, color="#193640", align="start"):
        svg.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{align}">{text}</text>'
        )

    label(46, 46, "AFTERHOURS    /    QWEN3 4B    •    PROMPTBREEDER", 15, 700, "#007969")
    label(46, 91, "Выбор первого действия поддержки", 32, 700)
    label(46, 123, "Точность на 8 отложенных сценариях   ·   12 сценариев для отбора промптов", 18)

    def x(i):
        return 260 + 100 * i

    def y(n):
        return 408 - 30 * n

    for n in range(0, 9, 2):
        label(208, y(n) + 5, f"{100 * n // 8}%", 15, 500, "#607176", "end")
        svg.append(f'<path d="M230 {y(n)}H885" stroke="#d6e0df" stroke-dasharray="5 5"/>')
    label(46, 442, "Поколение", 16, 600)
    for i in range(count + 1):
        label(x(i), 442, i, 16, 600, align="middle")
    for j, (key, (name, color)) in enumerate(labels.items()):
        scores = values[key]
        points = " ".join(f"{x(i)},{y(n)}" for i, n in enumerate(scores))
        svg.append(
            f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="{8 - 3 * j}" stroke-linejoin="round"/>'
        )
        h = 480 + j * 34
        label(46, h, name, 17, 700, color)
        for i, n in enumerate(scores):
            svg.append(
                f'<circle cx="{x(i)}" cy="{y(n)}" r="{11 - 3 * j}" fill="{color}" stroke="#fafaf6"><title>{name} · {i} · {n}/8</title></circle>'
            )
            label(x(i), h, f"{n}/8", 17, 600, color, "middle")
    return "\n".join(svg + ["</svg>"])


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(render(json.loads(Path(sys.argv[1]).read_text())))
