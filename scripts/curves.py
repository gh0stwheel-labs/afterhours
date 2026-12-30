"""Render observed paired transfer scores only, including gaps for failed rounds."""

import argparse
import csv
import json
from collections import Counter
from html import escape
from pathlib import Path

COLORS = ["#3177d4", "#269a76", "#ef9c16"]


def points(study):
    result = []
    for i, run in enumerate(study["rounds"], 1):
        report = run["report"] or {}
        ledger = report.get("ledger", {})
        votes = [
            p["checks"][side]["votes"]
            for p in run.get("pairs", [])
            for side in ("baseline", "candidate")
            if "votes" in p["checks"].get(side, {})
        ]
        row = dict(
            round=i,
            complete=bool(report.get("complete")),
            baseline=None,
            fixed=None,
            adaptive=None,
            n=None,
            decision=report.get("decision"),
            reason=report.get("error") or report.get("reason"),
            calls=ledger.get("total", {}).get("calls"),
            tokens=ledger.get("total", {}).get("tokens"),
            meta_tokens=ledger.get("meta_overhead", {}).get("tokens"),
            judge_calls=sum(c["role"] == "judge" and c["measured"] for c in run["calls"]),
            unanimous_sides=sum(max(v["pass"], v["fail"]) == 3 for v in votes),
            assessed_sides=len(votes),
            accepted_optimizer=report.get("decision") == "promote",
        )
        if row["complete"]:
            a, b = [report["arms"][key]["transfer"] for key in ("fixed", "adaptive")]
            if a["n"] != b["n"] or a["before"] != b["before"] or not a["n"]:
                raise ValueError("unmatched scores")
            row.update(baseline=a["before"], fixed=a["after"], adaptive=b["after"], n=a["n"])
        result.append(row)
    return result


def plot_usage(run, path):
    calls = [c for c in run["calls"] if c["role"] != "judge" and c["measured"]]
    if not calls or any("total_tokens" not in c["usage"] for c in calls):
        return
    totals = [0]
    meta = [0]
    for call in calls:
        value = call["usage"]["total_tokens"]
        totals.append(totals[-1] + value)
        meta.append(
            meta[-1] + (value if call["research_stage"] in ("mutation", "challenger") else 0)
        )
    top = max(10000, ((totals[-1] + 9999) // 10000) * 10000)

    def x(i):
        return 145 + 1050 * i / len(calls)

    def y(v):
        return 565 - 350 * v / top

    def number(v):
        return f"{v:,}".replace(",", " ")

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1380" height="820" viewBox="0 0 1380 820">',
        '<rect x="1" y="1" width="1378" height="818" rx="24" fill="white" stroke="#dbe2ea"/>',
        "<style>text{font-family:Arial,sans-serif;font-size:21px;fill:#48576d}.b{font-weight:bold;fill:#15253b}</style>",
        '<text x="55" y="56" class="b" style="letter-spacing:2px;font-size:18px">AFTERHOURS   /   RSI</text>',
        '<text x="54" y="113" class="b" style="font-size:37px">Как рос расход токенов Qwen по ходу раунда</text>',
        '<circle cx="65" cy="162" r="8" fill="#3678d9"/><text x="85" y="169">Все локальные вызовы</text>',
        '<circle cx="410" cy="162" r="8" fill="#e89c13"/><text x="430" y="169">Из них на изменение и проверку стратегии оптимизатора</text>',
    ]
    for tick in range(0, top + 1, 10000 * max(1, top // 80000)):
        svg.append(
            f'<path d="M145 {y(tick)} H1195" stroke="#dbe2eb" stroke-dasharray="6 5"/><text x="122" y="{y(tick) + 7}" text-anchor="end">{number(tick)}</text>'
        )
    for i in range(0, len(calls) + 1, max(1, (len(calls) + 8) // 9)):
        svg.append(f'<text x="{x(i)}" y="605" text-anchor="middle">{i}</text>')
    for values, color in ((totals, "#3678d9"), (meta, "#e89c13")):
        coords = " ".join(f"{x(i)},{y(v)}" for i, v in enumerate(values))
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="4"/>')
        for i, v in enumerate(values):
            svg.append(
                f'<circle cx="{x(i)}" cy="{y(v)}" r="6" fill="{color}" stroke="white" stroke-width="2"><title>{i} · {number(v)}</title></circle>'
            )
        svg.append(
            f'<text x="1218" y="{y(values[-1]) + 8}" style="fill:{color};font-weight:bold;font-size:25px">{number(values[-1])}</text>'
        )
    report = run["report"] or {}
    status = escape(str(report.get("error") or report.get("decision", "pending")))
    reviews = sum(c["role"] == "judge" and c["measured"] for c in run["calls"])
    svg += [
        '<text x="670" y="650" text-anchor="middle">Номер локального вызова</text>',
        '<path d="M52 682H1328" stroke="#dbe2eb"/>',
        f'<text x="54" y="733" class="b">Вызовы Qwen: {len(calls)}     ·     Оценки судей: {reviews}     ·     Итог: {status}</text>',
        '<text x="54" y="777">Учтены входные и выходные токены модели. Расход сессий судей в график не входит.</text></svg>',
    ]
    path.write_text("\n".join(svg))


def render(study, output):
    rows = points(study)
    if not rows:
        raise ValueError("empty study")
    with output.with_suffix(".csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    last = study["rounds"][-1]
    if last["manifest"]["plan"]["config"].get("offline_rsi"):
        plot_usage(last, output.with_name("usage.svg"))
    cfg = last["manifest"]["plan"]["config"]
    source = cfg["models"]["support"] if cfg["live"] else "Fixture · заданные ответы"
    width = max(1260, 160 * len(rows) + 220)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="830" viewBox="0 0 {width} 830">',
        '<rect width="100%" height="100%" rx="24" fill="white" stroke="#e1e5eb"/>',
    ]

    def label(x, y, value, size=22, color="#1c283b", anchor="start", weight=400):
        svg.append(
            f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{anchor}" font-family="Arial, sans-serif" font-size="{size}" font-weight="{weight}">{escape(str(value))}</text>'
        )

    label(54, 52, "AFTERHOURS    /    RSI", 18, "#47627f", weight=700)
    label(width - 54, 52, source, 20, "#47627f", "end")
    label(54, 107, "Доля решённых задач по раундам", 36, weight=700)
    label(
        54,
        147,
        "Новая контрольная выборка в каждом раунде  ·  Пропуск означает незавершённый раунд"
        if cfg["live"]
        else "Демонстрационные данные на заданных ответах",
        21,
        "#536373",
    )
    for j, name in enumerate(["Исходный агент", "Фиксированный оптимизатор", "RSI"]):
        x = [68, 387, 886][j]
        svg.append(f'<circle cx="{x}" cy="195" r="8" fill="{COLORS[j]}"/>')
        label(x + 18, 202, name)
    for value in range(0, 101, 25):
        y = 548 - value * 3
        svg.append(f'<path d="M130 {y}H{width - 62}" stroke="#d9dfe6" stroke-dasharray="6 6"/>')
        label(112, y + 7, f"{value}%", 19, "#536373", "end")
    previous = None
    for i, row in enumerate(rows):
        x = 175 + (width - 300) * (i + 0.5) / len(rows)
        label(x, 595, f"Раунд {i + 1}", 20, "#536373", "middle")
        if not row["complete"]:
            label(x, 385, "Нет итоговой оценки", 20, "#8b5361", "middle")
            label(x, 421, row["reason"] or "incomplete", 18, "#8b5361", "middle")
            previous = None
            continue
        values = [row[k] for k in ("baseline", "fixed", "adaptive")]
        ys = [548 - 300 * v / row["n"] for v in values]
        for j, y in enumerate(ys):
            if previous:
                px, py = previous
                svg.append(
                    f'<path d="M{px} {py[j]} L{x} {y}" stroke="{COLORS[j]}" stroke-width="{9 - 3 * j}"/>'
                )
            svg.append(
                f'<circle cx="{x}" cy="{y}" r="{15 - 5 * j}" fill="{COLORS[j]}" stroke="white"/>'
            )
        for v in set(values):
            label(x + 22, 548 - 300 * v / row["n"] + 6, f"{v}/{row['n']}", 18)
        previous = x, ys
    counts = Counter(c["role"] for c in last["calls"])
    svg.append(f'<path d="M54 632H{width - 54}" stroke="#dde4ec"/>')
    label(54, 676, "Последний раунд", 23, weight=700)
    label(
        54,
        718,
        f"Поддержка  {counts['support']}     Симулятор  {counts['simulator']}     Анализ  {counts['analyze']}     Рефлексия  {counts['reflect']}     Судейство  {counts['judge']}",
        21,
    )
    label(
        54,
        776,
        "В первом раунде стратегии совпадают. Принятое изменение впервые проверяется в следующем раунде.",
        20,
        "#536373",
    )
    output.with_suffix(".svg").write_text("\n".join(svg + ["</svg>"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    args = parser.parse_args()
    render(json.loads(args.study.read_text()), args.study.with_name("curves"))
