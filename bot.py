import os
import json
import datetime
from collections import defaultdict
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters, ConversationHandler
)

TOKEN = os.environ.get("BOT_TOKEN", "")
DATA_FILE = "data.json"

# States
MAIN, PICK_TRIGGERS, PICK_EMOTIONS, PICK_INTENSITY, ADD_NOTE, CONFIRM = range(6)

TRIGGERS = [
    "😰 Стресс", "☕ Кофе", "🍽 После еды", "🚗 За рулём",
    "😴 Скука", "🍺 Алкоголь", "👥 Компания", "🌅 Утро",
    "😤 Конфликт", "😩 Усталость", "😔 Одиночество", "👔 Коллеги курят"
]

EMOTIONS = [
    "😟 Тревога", "😠 Раздражение", "😑 Скука", "😢 Грусть",
    "😊 Радость", "😤 Напряжение", "😪 Усталость", "😞 Одиночество"
]

def load_data(user_id):
    try:
        with open(DATA_FILE) as f:
            all_data = json.load(f)
        return all_data.get(str(user_id), {"entries": [], "start_date": str(datetime.date.today()), "resisted": 0, "slips": 0})
    except:
        return {"entries": [], "start_date": str(datetime.date.today()), "resisted": 0, "slips": 0}

def save_data(user_id, data):
    try:
        with open(DATA_FILE) as f:
            all_data = json.load(f)
    except:
        all_data = {}
    all_data[str(user_id)] = data
    with open(DATA_FILE, "w") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)

def days_clean(start_date_str):
    try:
        start = datetime.date.fromisoformat(start_date_str)
        return (datetime.date.today() - start).days
    except:
        return 0

def make_toggle_keyboard(items, selected, prefix, cols=2):
    buttons = []
    row = []
    for i, item in enumerate(items):
        mark = "✅ " if item in selected else ""
        row.append(InlineKeyboardButton(mark + item, callback_data=f"{prefix}:{item}"))
        if len(row) == cols:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton("➡️ Далее", callback_data=f"{prefix}:DONE")])
    return InlineKeyboardMarkup(buttons)

def make_intensity_keyboard():
    row1 = [InlineKeyboardButton(str(i), callback_data=f"int:{i}") for i in range(1, 6)]
    row2 = [InlineKeyboardButton(str(i), callback_data=f"int:{i}") for i in range(6, 11)]
    return InlineKeyboardMarkup([row1, row2])

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = load_data(uid)
    days = days_clean(data["start_date"])
    text = (
        f"🚭 *Трекер отказа от никотина*\n\n"
        f"📅 Дней без сигарет: *{days}*\n"
        f"✅ Устоял раз: *{data['resisted']}*\n"
        f"⚠️ Срывов: *{data['slips']}*\n\n"
        "Что делаем?"
    )
    kb = ReplyKeyboardMarkup(
        [["🚨 Хочу курить", "📊 Статистика"],
         ["📅 Сбросить счётчик", "💡 Совет"]],
        resize_keyboard=True
    )
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=kb)
    return MAIN

async def urge(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["sel_triggers"] = []
    ctx.user_data["sel_emotions"] = []
    ctx.user_data["intensity"] = 5
    ctx.user_data["note"] = ""
    await update.message.reply_text(
        "Окей, фиксируем. Что сейчас происходит?\n*Выбери триггеры* (можно несколько):",
        parse_mode="Markdown",
        reply_markup=make_toggle_keyboard(TRIGGERS, [], "trig")
    )
    return PICK_TRIGGERS

async def toggle_trigger(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    val = q.data.split(":", 1)[1]
    if val == "DONE":
        await q.edit_message_text(
            "Теперь *эмоции* — что чувствуешь?",
            parse_mode="Markdown",
            reply_markup=make_toggle_keyboard(EMOTIONS, ctx.user_data.get("sel_emotions", []), "emo")
        )
        return PICK_EMOTIONS
    sel = ctx.user_data.get("sel_triggers", [])
    if val in sel:
        sel.remove(val)
    else:
        sel.append(val)
    ctx.user_data["sel_triggers"] = sel
    await q.edit_message_reply_markup(make_toggle_keyboard(TRIGGERS, sel, "trig"))
    return PICK_TRIGGERS

async def toggle_emotion(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    val = q.data.split(":", 1)[1]
    if val == "DONE":
        await q.edit_message_text(
            "Насколько сильное желание? Оцени от 1 до 10:",
            reply_markup=make_intensity_keyboard()
        )
        return PICK_INTENSITY
    sel = ctx.user_data.get("sel_emotions", [])
    if val in sel:
        sel.remove(val)
    else:
        sel.append(val)
    ctx.user_data["sel_emotions"] = sel
    await q.edit_message_reply_markup(make_toggle_keyboard(EMOTIONS, sel, "emo"))
    return PICK_EMOTIONS

async def pick_intensity(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    val = int(q.data.split(":")[1])
    ctx.user_data["intensity"] = val
    emoji = "🟢" if val <= 3 else "🟡" if val <= 6 else "🔴"
    await q.edit_message_text(
        f"Интенсивность: {emoji} *{val}/10*\n\nДобавь заметку (или отправь `-` чтобы пропустить):",
        parse_mode="Markdown"
    )
    return ADD_NOTE

async def add_note(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    note = update.message.text.strip()
    if note == "-":
        note = ""
    ctx.user_data["note"] = note
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Устоял — не закурил", callback_data="result:resisted")],
        [InlineKeyboardButton("🚬 Был срыв", callback_data="result:slip")]
    ])
    await update.message.reply_text("Что произошло в итоге?", reply_markup=kb)
    return CONFIRM

async def confirm_result(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    result = q.data.split(":")[1]
    uid = update.effective_user.id
    data = load_data(uid)

    entry = {
        "time": datetime.datetime.now().isoformat(),
        "triggers": ctx.user_data.get("sel_triggers", []),
        "emotions": ctx.user_data.get("sel_emotions", []),
        "intensity": ctx.user_data.get("intensity", 5),
        "note": ctx.user_data.get("note", ""),
        "slip": result == "slip"
    }
    data["entries"].insert(0, entry)

    if result == "slip":
        data["slips"] += 1
        data["start_date"] = str(datetime.date.today())
        msg = "⚠️ Записано. Не сдавайся — каждый срыв это данные, а не провал. Счётчик сброшен, начинаем заново 💪"
    else:
        data["resisted"] += 1
        msg = f"✅ Молодец, устоял! Это уже {data['resisted']} раз. Каждая победа считается 🏆"

    save_data(uid, data)
    await q.edit_message_text(msg)

    kb = ReplyKeyboardMarkup(
        [["🚨 Хочу курить", "📊 Статистика"],
         ["📅 Сбросить счётчик", "💡 Совет"]],
        resize_keyboard=True
    )
    await q.message.reply_text("Что дальше?", reply_markup=kb)
    return MAIN

async def stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = load_data(uid)
    entries = data["entries"]
    days = days_clean(data["start_date"])

    if not entries:
        await update.message.reply_text("Пока нет записей. Нажми '🚨 Хочу курить' когда возникнет желание.")
        return MAIN

    trig_count = defaultdict(int)
    emo_count = defaultdict(int)
    intensities = []
    for e in entries:
        for t in e.get("triggers", []):
            trig_count[t] += 1
        for em in e.get("emotions", []):
            emo_count[em] += 1
        intensities.append(e.get("intensity", 5))

    top_trigs = sorted(trig_count.items(), key=lambda x: -x[1])[:3]
    top_emos = sorted(emo_count.items(), key=lambda x: -x[1])[:3]
    avg_int = sum(intensities) / len(intensities) if intensities else 0

    text = (
        f"📊 *Твоя статистика*\n\n"
        f"📅 Дней без сигарет: *{days}*\n"
        f"✅ Устоял: *{data['resisted']}* раз\n"
        f"⚠️ Срывов: *{data['slips']}*\n"
        f"📝 Записей всего: *{len(entries)}*\n"
        f"🌡 Средняя интенсивность: *{avg_int:.1f}/10*\n\n"
    )
    if top_trigs:
        text += "🔥 *Главные триггеры:*\n"
        for t, c in top_trigs:
            text += f"  {t} — {c} раз\n"
    if top_emos:
        text += "\n💭 *Частые эмоции:*\n"
        for e, c in top_emos:
            text += f"  {e} — {c} раз\n"

    await update.message.reply_text(text, parse_mode="Markdown")
    return MAIN

async def reset_counter(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = load_data(uid)
    data["start_date"] = str(datetime.date.today())
    save_data(uid, data)
    await update.message.reply_text("📅 Счётчик сброшен. Сегодня — день 0. Ты справишься 💪")
    return MAIN

TIPS = [
    "💧 Выпей стакан воды. Желание курить часто проходит за 3–5 минут.",
    "🫁 Сделай 4 глубоких вдоха — это активирует парасимпатическую нервную систему и снижает тягу.",
    "🚶 Выйди на 5-минутную прогулку. Движение снижает уровень кортизола.",
    "🧠 Желание закурить — это волна. Оно нарастает, достигает пика и проходит. Дай ему пройти.",
    "📱 Открой трекер и посмотри на цифру 'устоял раз'. Каждое следующее нажатие делает тебя сильнее.",
    "🤏 Сожми и разожми кулаки 10 раз. Физический выход снимает напряжение.",
    "⏱ Поставь таймер на 10 минут. Если через 10 минут ещё захочешь — снова поставь на 10.",
    "🎯 Вспомни, зачем ты это начал. Запиши одну причину прямо сейчас."
]

import random

async def tip(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(random.choice(TIPS))
    return MAIN

async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Отменено.")
    return MAIN

def main():
    app = ApplicationBuilder().token(TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start), MessageHandler(filters.Regex("^🚨"), urge)],
        states={
            MAIN: [
                MessageHandler(filters.Regex("^🚨"), urge),
                MessageHandler(filters.Regex("^📊"), stats),
                MessageHandler(filters.Regex("^📅"), reset_counter),
                MessageHandler(filters.Regex("^💡"), tip),
            ],
            PICK_TRIGGERS: [CallbackQueryHandler(toggle_trigger, pattern="^trig:")],
            PICK_EMOTIONS: [CallbackQueryHandler(toggle_emotion, pattern="^emo:")],
            PICK_INTENSITY: [CallbackQueryHandler(pick_intensity, pattern="^int:")],
            ADD_NOTE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_note)],
            CONFIRM: [CallbackQueryHandler(confirm_result, pattern="^result:")],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True
    )

    app.add_handler(conv)
    print("Bot started...")
    app.run_polling()

if __name__ == "__main__":
    main()
