import asyncio
import datetime as dt
import html
import logging
from itertools import count
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes
import telegram.error

from app import pipeline
from app.config import settings
from app.rag import letter_for as pipeline_letter

MSK = ZoneInfo("Europe/Moscow")
SID = count(1)
SESSIONS: dict[int, dict] = {}
MSG2SID: dict[int, int] = {}

log = logging.getLogger("radarbot")

def card(v: dict) -> tuple[str, InlineKeyboardMarkup]:
    money = (f"{v['salary_from'] or '?'}–{v['salary_to'] or '?'} {v['currency'] or 'RUR'}"
             if (v["salary_from"] or v["salary_to"]) else "не указана")
    mark = {"apply": "🟢", "maybe": "🟡", "skip": "🔴"}.get(v["verdict"], "⚪")
    text = (f"{mark} <b>{html.escape(v['title'])}</b> — {v['score']}/100\n"
            f"🏢 {html.escape(v['company'] or '—')} · 💰 {money}\n"
            f"📝 {html.escape(v['summary'] or '')}\n"
            f"🔗 <a href=\"{v['url']}\">Открыть вакансию</a>")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("👍", callback_data=f"up:{v['id']}"),
         InlineKeyboardButton("👎", callback_data=f"down:{v['id']}")],
        [InlineKeyboardButton("✉️ Письмо", callback_data=f"letter:{v['id']}")],
    ])
    return text, kb

async def close_open_sessions(chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    for sid in [k for k, v in SESSIONS.items() if v["chat_id"] == chat_id]:
        s = SESSIONS.pop(sid)
        for mid in s["messages"]:
            try:
                await context.bot.delete_message(chat_id, mid)
            except Exception:
                pass
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id, message_id=s["control"],
                text=f"✅ Опрос закончен. Голосов: {s['votes']} из {s['total']}.")
        except Exception:
            pass

async def send_digest(chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    await close_open_sessions(chat_id, context)
    top = await asyncio.to_thread(pipeline.get_digest)
    if not top:
        await context.bot.send_message(chat_id, "Радар: новых вакансий нет. Отдыхаем 😎")
        return
    sid = next(SID)
    SESSIONS[sid] = {"chat_id": chat_id, "messages": [], "votes": 0, "total": len(top)}
    for v in top:
        text, kb = card(v)
        m = await context.bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)
        SESSIONS[sid]["messages"].append(m.message_id)
        MSG2SID[m.message_id] = sid
    ctrl = await context.bot.send_message(
        chat_id, f"🗳 Опрос #{sid}: голосуй за любые вакансии и закрой, когда готов.",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Закрыть опрос", callback_data=f"close:{sid}")]]))
    SESSIONS[sid]["control"] = ctrl.message_id

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Радар на связи 🎯 /digest — топ-5 сейчас; ежедневно в 09:00 МСК.")

async def cmd_digest(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_digest(update.effective_chat.id, context)

async def on_vote(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    signal, vacancy_id = q.data.split(":", 1)
    await asyncio.to_thread(pipeline.save_feedback, vacancy_id, signal)
    sid = MSG2SID.get(q.message.message_id)
    if sid in SESSIONS:
        SESSIONS[sid]["votes"] += 1
    await q.answer()
    mark = "👍" if signal == "up" else "👎"
    await q.edit_message_text(
        q.message.text_html + f"\n\n✅ Голос учтён: {mark}",
        parse_mode="HTML", reply_markup=None)

async def on_close(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    sid = int(q.data.split(":", 1)[1])
    s = SESSIONS.pop(sid, None)
    await q.answer()
    if not s:
        await q.edit_message_text("Опрос уже закрыт.")
        return
    for mid in s["messages"]:
        try:
            await context.bot.delete_message(s["chat_id"], mid)
        except Exception:
            pass
    await q.edit_message_text(
        f"✅ Опрос закончен. Голосов: {s['votes']} из {s['total']}.", reply_markup=None)

async def daily_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_digest(int(settings.telegram_chat_id), context)

async def on_letter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    vacancy_id = q.data.split(":", 1)[1]
    await q.answer("Пишу письмо...")
    letter = await asyncio.to_thread(pipeline_letter, vacancy_id)
    await context.bot.send_message(q.message.chat_id, f"✉️ Сопроводительное:\n\n{letter}")

async def _post_init(application: Application) -> None:
    me = await application.bot.get_me()
    log.info("Бот @%s запущен, polling активен", me.username)

async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    err = context.error
    if isinstance(err, telegram.error.NetworkError):
        log.warning("сеть моргнула: %s — retry", err)
        return
    log.exception("необработанная ошибка: %s", err)

def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log.info("Радар-бот стартует: handlers start/digest/vote/close/letter, daily 09:00 MCK")
    app = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .post_init(_post_init)
        .read_timeout(30)
        .connect_timeout(20)
        .get_updates_read_timeout(35)
        .build()
    )
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("digest", cmd_digest))
    app.add_handler(CallbackQueryHandler(on_vote, pattern=r"^(up|down):"))
    app.add_handler(CallbackQueryHandler(on_close, pattern=r"^close:"))
    app.add_handler(CallbackQueryHandler(on_letter, pattern=r"^letter:"))
    app.add_error_handler(on_error)
    app.job_queue.run_daily(daily_job, time=dt.time(9, 0, tzinfo=MSK))
    app.run_polling(timeout=30, bootstrap_retries=-1)

if __name__ == "__main__":
    main()