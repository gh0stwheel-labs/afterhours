"""All demo screens are projections of observed trials, never simulated progress."""

from __future__ import annotations

from psycopg.types.json import Jsonb

from .contracts import Data
from .db import DB

DECISIONS = {
    "promote": "Урок принят в песочнице",
    "reject": "Урок отклонён",
    "insufficient": "Недостаточно данных",
    "stale": "Базовая версия изменилась",
    "no_change": "Без изменений",
}
REASONS = {
    "all_checks_passed": "Ошибка исправлена, обязательные проверки пройдены.",
    "regression": "Новое правило нарушило обязательную проверку.",
    "failed_replay": "Не удалось исправить исходную ошибку.",
    "not_reproduced": "Исходная ошибка не повторилась.",
    "no_change": "Нового урока нет.",
    "budget_limit": "Достигнут предел расходов или токенов.",
    "self_judge": "Модель оценки совпадает с моделью агента или автора урока.",
    "knowledge_gap": "Нужно уточнить правила у владельца.",
    "loss": "На новой задаче результат ухудшился.",
    "threshold": "Порог улучшения не достигнут.",
    "critical": "Обнаружено критическое нарушение.",
}


def summary(report: Data) -> str:
    if not report.get("metrics"):
        return str(report.get("decision", "Нет опыта"))
    metrics = report["metrics"]
    usage = report["usage"]
    n = metrics["n"]
    compare = (
        f"Решено {metrics['baseline']}/{n} → {metrics['candidate']}/{n}. "
        f"Победы {metrics['wins']}, поражения {metrics['losses']}. "
        f"Оба справились {metrics['both_pass']}, оба не справились {metrics['both_fail']}."
        if n
        else "До проверки на новых задачах дело не дошло."
    )
    cost = (
        f"{usage['tokens']} токенов, {usage['usd']} USD, резерв {usage['reserved_usd']} USD"
        if report["source"] == "live"
        else "Синтетические ответы, 0 USD"
    )
    decision = DECISIONS.get(report["decision"], report["decision"])
    reason = REASONS.get(report["reason"], report["reason"])
    return (
        f"{decision}\n{reason}\n\n{compare}\n"
        f"Проверено групп {len(report['groups'])}\n"
        f"Активна {report['active'][:8]} на момент решения.\n"
        f"{usage['calls']} вызовов · {cost}\nНеопределённый исход {report['unknown']}/{report['analyzed']}"
    )


def screens(artifact: Data) -> list[str]:
    report = artifact["report"]
    plan = artifact["manifest"]["plan"]
    recorded = plan["source"] == "live"
    label = (
        "Recorded · "
        + artifact["created"][:10]
        + " · "
        + str(plan["config"]["models"]["support"])
        + " / "
        + str(plan["config"]["models"]["judge"])
        if recorded
        else "Fixture · синтетические ответы"
    )
    trials = artifact["trials"]
    ref = artifact["manifest"].get("source_checkpoint")
    source = next(
        (
            t
            for t in trials
            if t["stage"] == "experience" and any(x["checkpoint"] == ref for x in t["traces"])
        ),
        trials[0] if trials else None,
    )

    def transcript(row: Data) -> str:
        return "\n".join(
            ("Клиент" if e["kind"] == "customer" else "Агент") + " · " + e["text"]
            for tr in row["traces"]
            for e in tr["events"]
            if "text" in e
        )

    result = []
    if source:
        analysis = source.get("analysis") or {}
        failures = analysis.get("failures", [])
        result.append(("Ошибка" if failures else "Диалог") + "\n" + transcript(source))
        if failures:
            f = failures[0]
            result.append(
                f"Разбор · шаг {f['step_id']}\n{f['hypothesis']}\n{f['expected_behavior']}"
            )
        else:
            result.append("Разбор · " + analysis.get("task_success", "unknown"))
    replay = next((t for t in trials if t["stage"] == "replay" and t["arm"] == "candidate"), None)
    if replay:
        result.append(
            "Урок\n"
            + str(artifact["manifest"]["rule"] or "Снять прежнее правило")
            + "\n\n"
            + transcript(replay)
        )
    guard = next(
        (t for t in trials if t["stage"] == "regression" and t["arm"] == "candidate"), None
    )
    if guard:
        result.append("Контрпример\n" + transcript(guard))
    result.append("Сравнение\n" + summary(report))
    return [label + "\n" + line[:3600] for line in result]


async def showcase(db: DB, kind: str, artifact: Data) -> None:
    await db.execute(
        """INSERT INTO showcases(kind,screens) VALUES(%s,%s)
        ON CONFLICT(kind) DO UPDATE SET screens=excluded.screens,created=now()""",
        kind,
        Jsonb(screens(artifact)),
    )


async def view(db: DB, scope: Data, command: str) -> str:
    sid = scope["id"]
    if command == "/memory":
        lessons = await db.memory(sid, scope["active"])
        return (
            "Активная память "
            + str(scope["active"])[:8]
            + "\n"
            + ("\n".join(r["content"] for r in lessons) or "Пока нет уроков.")
        )
    if command == "/versions":
        versions = await db.all(
            "SELECT id,parent FROM versions WHERE scope=%s ORDER BY created DESC LIMIT 30", sid
        )
        return "\n".join(
            f"{r['id'][:8]} ← {(r['parent'] or 'начало')[:8]}"
            + (" · активна" if r["id"] == scope["active"] else "")
            for r in versions
        )
    if command == "/inspect":
        row = await db.one(
            """SELECT t.events,t.facts,t.environment FROM traces t JOIN sessions s ON s.id=t.session_id
            WHERE s.scope=%s AND s.origin='chat' ORDER BY t.created DESC LIMIT 1""",
            sid,
        )
        if not row:
            return "Сначала напишите сообщение."
        tools = [e["name"] for e in row["events"] if e["kind"] == "tool"]
        last = row["events"][-1]
        return (
            f"Шаг {last['step']} · {last['text']}\nФакты {row['facts']}\nИнструменты {tools or '—'}\n"
            f"Источники {last['sources']}\nСостояние {row['environment']['status']}. "
            "Успех задачи неизвестен без эталона."
        )
    job = await db.one(
        "SELECT report,status,proposal FROM experiments WHERE scope=%s ORDER BY created DESC LIMIT 1",
        sid,
    )
    if not job:
        return "Сравнения пока нет. Запустите /dream."
    if job["report"]:
        if command == "/compare":
            r = job["report"]
            comparison = f"{r['baseline'][:8]} → {(r.get('candidate') or '—')[:8]}"
            return comparison + "\n" + summary(r)
        return summary(job["report"])
    return str(job["status"])
