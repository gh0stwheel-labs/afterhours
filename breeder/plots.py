"""Exact, unsmoothed held-out curves and paired endpoints."""

import json
import sys
from pathlib import Path

INK = "#142e39"
MUTED = "#536975"
FIX = "#b85827"
RSI = "#007868"
BASE = "#5779ae"


class Chart:
    def __init__(self, title, subtitle):
        self.parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 640" font-family="system-ui,sans-serif">',
            '<rect width="1080" height="640" rx="24" fill="#fafbf8"/>',
        ]
        self.label(
            50,
            48,
            "AFTERHOURS    /    QWEN3 4B     •     PROMPTBREEDER     /     10 SEEDS",
            16,
            RSI,
            "start",
            700,
        )
        self.label(50, 98, title, 34, INK, "start", 700)
        self.label(50, 134, subtitle, 19, MUTED, "start")

    def label(self, x, y, text, size=17, color=INK, anchor="middle", weight=500):
        self.parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{text}</text>'
        )

    def line(self, x, y, x2, y2, color="#dae2e3", width=1, dash="none"):
        self.parts.append(
            f'<path d="M{x} {y}L{x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>'
        )

    def svg(self):
        return "\n".join(self.parts + ["</svg>"])


def curves(data):
    c = Chart(
        "Точность по поколениям",
        "Среднее по 10 запускам на тех же 8 тестовых задачах. Каждая точка — 80 решений.",
    )

    def x(i):
        return 110 + 75 * i

    def y(p):
        return 446 - 2.6 * p

    for p in range(0, 101, 25):
        c.label(86, y(p) + 6, f"{p}%", 16, MUTED, "end")
        c.line(100, y(p), 1024, y(p))
    base = data["accuracy"]["fixed"][0]
    c.line(100, y(base), 1024, y(base), BASE, 2, "7 6")
    for i in range(13):
        c.label(x(i), 479, i)
    c.label(110, 163, f"Baseline   {base:g}%", 16, BASE, "start", 700)
    c.label(48, 515, "Fixed", 16, FIX)
    c.label(48, 549, "RSI", 16, RSI)
    for key, color, h, r in [("fixed", FIX, 515, 7), ("rsi", RSI, 549, 4)]:
        values = data["accuracy"][key]
        for i, p in enumerate(values):
            if i:
                c.line(x(i - 1), y(values[i - 1]), x(i), y(p), color, 3)
            c.parts.append(
                f'<circle cx="{x(i)}" cy="{y(p)}" r="{r}" fill="{color}"><title>{key} · {i} · {p:g}%</title></circle>'
            )
            c.label(x(i), h, f"{p:g}", 16, color, weight=700)
    c.label(
        50,
        606,
        "По горизонтали — поколение. В таблице указана точность в процентах.",
        17,
        MUTED,
        "start",
    )
    return c.svg()


def endpoints(data):
    c = Chart(
        "RSI и Fixed на последнем поколении",
        "Каждая строка — один seed. Разница в числе верных ответов на 8 задачах.",
    )
    c.label(106, 179, "Seed", 16, MUTED)
    c.label(229, 179, "Fixed", 16, FIX)
    c.label(323, 179, "RSI", 16, RSI)
    c.label(711, 179, "RSI − Fixed", 16, MUTED)
    extent = max(1, max(abs(r["rsi"]["test"][-1] - r["fixed"]["test"][-1]) for r in data["runs"]))
    for i, run in enumerate(data["runs"]):
        y = 210 + 36 * i
        f = run["fixed"]["test"][-1]
        r = run["rsi"]["test"][-1]
        delta = r - f
        col = RSI if delta > 0 else FIX if delta < 0 else MUTED
        c.label(106, y + 6, run["seed"])
        c.label(229, y + 6, f"{f}/8", 18, FIX)
        c.label(323, y + 6, f"{r}/8", 18, RSI)
        c.line(422, y, 1000, y)
        stop = 711 + delta * 244 / extent
        c.line(711, y, stop, y, col, 14)
        c.label(
            stop + (12 if delta >= 0 else -12),
            y + 6,
            f"{delta:+d}" if delta else "0",
            17,
            col,
            "start" if delta >= 0 else "end",
            700,
        )
    c.line(711, 191, 711, 553, MUTED)
    p = data["paired"]
    c.label(
        50,
        603,
        f"RSI    ·    Побед   {p['wins']}       Ничьих   {p['ties']}       Поражений   {p['losses']}       /       Средняя разница   {p['delta_pp']:+g} п.п.",
        20,
        INK,
        "start",
        700,
    )
    return c.svg()


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    for name, plot in (("generations", curves), ("seeds", endpoints)):
        Path(f"site/qwen-{name}.svg").write_text(plot(data))
