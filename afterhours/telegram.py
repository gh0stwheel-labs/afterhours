"""Private chats with text keyboards only. No callback data, raw updates or IDs in storage."""

import asyncio
import os

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramAPIError
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, Update

from .budget import forecast
from .contracts import Invalid, Transient, digest
from .db import DB, connect
from .experiment import enqueue, manifest
from .fixture import DEPOSIT
from .privacy import NOTICE, WARNING, owner
from .provider import authorized, profile
from .service import chat
from .views import summary, view

HOME = ["Попробовать", "Как агент учится", "Разобрать диалог"]
NEXT = {
    "helpful": [
        "Разобрать ошибку",
        "Посмотреть урок",
        "Проверить на покупке",
        "Сравнить результаты",
    ],
    "harmful": [
        "Почему агент ошибся",
        "Посмотреть широкое правило",
        "Найти лишний вопрос",
        "Узнать решение",
    ],
    "recorded": [f"Далее · шаг {i}" for i in range(2, 6)],
}
PAGES = {
    name: (kind, index) for kind, options in NEXT.items() for index, name in enumerate(options, 1)
}
LABELS = {"fixture": "Fixture · синтетические ответы", "live": "Live · новые вызовы моделей"}
VIEWS = {"/inspect", "/memory", "/versions", "/compare", "/report"}
PHASES = {
    "queued": "В очереди",
    "experience": "Разбор ошибок",
    "reflection": "Формулирую урок",
    "replay": "Повторяю первый шаг",
    "regression": "Проверяю контрпримеры",
    "evaluation": "Сравниваю версии",
}


def keyboard(labels: list[str]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=x)] for x in labels], resize_keyboard=True
    )


async def accept(db: DB, identity: str, update: int) -> bool:
    if not await db.one(
        "INSERT INTO processed(update_id,owner) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING update_id",
        update,
        identity,
    ):
        return False
    recent = await db.one(
        "SELECT count(*) n FROM processed WHERE owner=%s AND created>now()-interval '1 minute'",
        identity,
    )
    return bool(recent["n"] <= 30)


async def monitor(status: Message, sid: str, eid: str, label: str) -> None:
    previous = ""
    for _ in range(460):
        async with connect() as db:
            job = await db.one(
                """SELECT e.status,e.decision,e.report,(SELECT count(*) FROM pairs WHERE experiment=e.id) n
                FROM experiments e WHERE e.scope=%s AND e.id=%s""",
                sid,
                eid,
            )
        if not job or job["decision"] == "cancelled":
            return
        body = (
            summary(job["report"])
            if job["report"]
            else f"{PHASES.get(job['status'], job['status'])} · пар завершено {job['n']}"
        )
        if body != previous:
            await status.edit_text(f"{NOTICE}\n{label}\n{body}")
            previous = body
        if job["decision"]:
            return
        await asyncio.sleep(2)


async def demo_screen(db: DB, selection: str) -> tuple[str, list[str]]:
    kind, page = "helpful", 0
    if selection == "Ошибка правила":
        kind = "harmful"
    elif selection == "/recorded":
        kind = "recorded"
    elif selection in PAGES:
        kind, page = PAGES[selection]
    row = await db.one("SELECT screens FROM showcases WHERE kind=%s", kind)
    if not row or page >= len(row["screens"]):
        return "Пока нет сохранённого показа. Доступен /demo после запуска CLI.", HOME
    labels = (
        [NEXT[kind][page]]
        if page + 1 < len(row["screens"])
        else (["Ошибка правила"] if kind == "helpful" else HOME)
    )
    return row["screens"][page], labels


async def handle(message: Message, event_update: Update) -> None:
    if (
        not message.text
        or not message.from_user
        or message.from_user.id != message.chat.id
        or message.chat.type != "private"
    ):
        return
    identity = owner(message.from_user.id)
    request = message.text.strip()
    cmd = dict(zip(HOME, ["/chat", "/demo", "/inspect"], strict=True)).get(request, request)
    try:
        async with connect() as db:
            if not await accept(db, identity, event_update.update_id):
                return
            if cmd == "/start":
                await message.answer(WARNING, reply_markup=keyboard(HOME))
                return
            if cmd in ("/demo", "Ошибка правила", "/recorded") or cmd in PAGES:
                body, labels = await demo_screen(db, cmd)
                await message.answer(f"{NOTICE}\n{body}", reply_markup=keyboard(labels))
                return
            if cmd == "/reset":
                for row in await db.all(
                    "SELECT id FROM scopes WHERE owner=%s AND NOT closed", identity
                ):
                    await db.reset(row["id"], identity)
                await message.answer(
                    NOTICE + "\nДиалог закрыт. Новые шаги отменены.", reply_markup=keyboard(HOME)
                )
                return
            dream = cmd in {
                "/dream",
                "Запустить эксперимент",
                "/report",
                "/compare",
                "/versions",
                "/memory",
            }
            mode = "live" if authorized(identity, not dream) else "fixture"
            label = LABELS[mode]
            s = await db.scope(identity, mode)
            labels = HOME
            if cmd == "/chat":
                await db.execute(
                    "UPDATE sessions SET status='closed' WHERE origin='chat' AND scope=%s", s["id"]
                )
                body = "Напишите свой вопрос или начните с примера. " + WARNING
                labels = [DEPOSIT]
            elif cmd in VIEWS:
                body = await view(db, s, cmd)
            elif cmd == "/dream":
                cfg = profile(mode == "live")
                preview = (await forecast(db))["estimated_usd"] if mode == "live" else "0"
                await db.execute(
                    """INSERT INTO confirmations(scope,configuration) VALUES(%s,%s)
                    ON CONFLICT(scope) DO UPDATE SET created=now(),configuration=excluded.configuration""",
                    s["id"],
                    digest(manifest(mode == "live")),
                )
                body = (
                    f"Только синтетические диалоги. Один урок, до {cfg['calls']} запросов "
                    f"и {cfg['seconds']} с. Лимит {cfg.get('CYCLE_USD', '0')} USD. "
                    f"Оценка по синтетическому примеру {preview} USD. Ваши сообщения не используются."
                )
                labels = ["Запустить эксперимент"]
            elif cmd == "Запустить эксперимент":
                confirm = await db.one(
                    """DELETE FROM confirmations WHERE scope=%s AND created>now()-interval '5 minutes'
                    AND configuration=%s RETURNING scope""",
                    s["id"],
                    digest(manifest(mode == "live")),
                )
                if not confirm:
                    raise Invalid("confirm_first")
                eid = await enqueue(db, s)
                # Bot API edits only messages without a reply keyboard; monitor() edits this one.
                status = await message.answer(f"{NOTICE}\n{label}\nЗапуск принят.")
                await monitor(status, s["id"], eid, label)
                return
            else:
                body = await chat(db, s, cmd)
            await message.answer(f"{NOTICE}\n{label}\n{body[:3800]}", reply_markup=keyboard(labels))
    except TelegramAPIError:
        return
    except Invalid as exc:
        msg = {
            "unsafe_input": "Замените чувствительные сведения вымышленными.",
            "confirm_first": "Сначала откройте /dream.",
            "busy": "Дождитесь предыдущего ответа.",
            "budget_limit": "Достигнут лимит расходов.",
        }.get(str(exc), "Не удалось выполнить запрос. Проверьте /report или начните /chat.")
        if isinstance(exc, Transient):
            msg = "Временный сбой. Повторите сообщение."
        await message.answer(NOTICE + "\n" + msg, reply_markup=keyboard(HOME))
    except Exception:
        await message.answer(NOTICE + "\nСервис временно недоступен.")


async def poll() -> None:
    if not os.getenv("TELEGRAM_TOKEN") or not os.getenv("OWNER_SECRET"):
        raise Invalid("missing_bot_configuration")
    dispatcher = Dispatcher()
    dispatcher.message.register(handle, F.chat.type == "private", F.text)
    async with Bot(os.environ["TELEGRAM_TOKEN"]) as bot:
        await dispatcher.start_polling(bot, allowed_updates=["message"], tasks_concurrency_limit=16)
