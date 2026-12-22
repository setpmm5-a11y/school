# -*- coding: utf-8 -*-
"""
Telegram-бот для подготовки к самостоятельным и контрольным по истории.

ВОПРОСЫ МОЖНО ДОБАВЛЯТЬ БЕЗ ПЕРЕЗАПУСКА БОТА ЧЕРЕЗ GOOGLE ТАБЛИЦУ:
1. Создайте таблицу с колонками (первая строка — заголовки):
   Тема | Вопрос | Вариант 1 | Вариант 2 | Вариант 3 | Вариант 4 | Правильный (1-4) | Пояснение
2. Файл → Поделиться → Опубликовать в интернете → выберите лист → формат CSV.
3. Вставьте полученную ссылку в GOOGLE_SHEET_URL ниже.
4. Бот обновляет вопросы из таблицы каждые 30 минут (команда /reload — принудительно).

Запуск: pip install python-telegram-bot, затем python history_bot.py
"""

import random
import logging
import csv
import io
import threading
import time
import urllib.request

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters,
    ContextTypes
)

TOKEN = "9250948953:AAFInccQEnwVVLSLFh9nJTiKCSBEqG4oAM0"

# Ссылка на опубликованную Google-таблицу (CSV). Оставьте пустой "" — тогда
# бот использует только встроенные вопросы.
GOOGLE_SHEET_URL = ""

EXAM_SIZE = 5                 # сколько вопросов в контрольной
SHEET_REFRESH_MIN = 30

# Укажите Telegram ID администраторов в переменной окружения ADMIN_IDS:
# ADMIN_IDS=6348150436
ADMIN_IDS = {int(x) for x in __import__("os").getenv("ADMIN_IDS", "6348150436").split(",") if x.strip().isdigit()}
ADMIN_QUESTIONS_FILE = "admin_questions.json"        # как часто обновлять вопросы из таблицы

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------
# ВСТРОЕННАЯ БАЗА ВОПРОСОВ
# формат: (вопрос, [варианты], индекс верного (с 0), пояснение)
# ---------------------------------------------------------
QUESTIONS = {
    "Россия в первой половине XIX века": [
        ("Какое событие стало началом Отечественной войны 1812 года?",
         ["Переход армии Наполеона через Неман", "Бородинское сражение", "Взятие Парижа", "Тильзитский мир"], 0,
         "В июне 1812 года армия Наполеона вторглась в Россию, перейдя реку Неман."),
        ("Кто командовал русской армией в период Отечественной войны 1812 года?",
         ["М. И. Кутузов", "А. В. Суворов", "М. Б. Барклай-де-Толли", "П. И. Багратион"], 0,
         "Михаил Илларионович Кутузов был назначен главнокомандующим в августе 1812 года."),
        ("В каком году состоялось восстание декабристов?",
         ["1825", "1812", "1830", "1848"], 0,
         "Восстание произошло в Петербурге 14 декабря 1825 года."),
        ("Как называлась политика Николая I, основанная на формуле «Православие, самодержавие, народность»?",
         ["Теория официальной народности", "Гласность", "Перестройка", "Военный коммунизм"], 0,
         "Формула официальной народности была предложена министром просвещения С. С. Уваровым."),
        ("Какое событие завершило Крымскую войну?",
         ["Подписание Парижского мирного договора", "Венский конгресс", "Берлинский конгресс", "Тильзитский мир"], 0,
         "Парижский мирный договор был подписан в 1856 году."),
    ],
    "Россия во второй половине XIX века": [
        ("Кто отменил крепостное право в России?",
         ["Александр II", "Николай I", "Александр III", "Николай II"], 0,
         "Манифест об отмене крепостного права был издан Александром II в 1861 году."),
        ("В каком году была проведена земская реформа?",
         ["1864", "1856", "1874", "1881"], 0,
         "Земская реформа 1864 года создала органы местного самоуправления."),
        ("Как назывались суды, созданные в ходе реформы 1864 года?",
         ["Мировые и окружные суды", "Приказные избы", "Трибуналы", "Военные коллегии"], 0,
         "Судебная реформа ввела гласный, состязательный и более независимый суд."),
        ("Какое государство стало главным противником России в русско-турецкой войне 1877–1878 годов?",
         ["Османская империя", "Франция", "Пруссия", "Австро-Венгрия"], 0,
         "Война велась против Османской империи; Россия поддерживала балканские народы."),
        ("Как называлась организация народников, участники которой совершили покушение на Александра II?",
         ["Народная воля", "Земля и воля (первоначальная)", "Союз спасения", "Черный передел"], 0,
         "«Народная воля» организовала убийство Александра II в 1881 году."),
    ],
    "Россия на рубеже XIX–XX веков": [
        ("Какое событие произошло 9 января 1905 года в Петербурге?",
         ["Кровавое воскресенье", "Начало Февральской революции", "Восстание декабристов", "Октябрьский переворот"], 0,
         "Мирное шествие рабочих к Зимнему дворцу было разогнано войсками."),
        ("Как назывался манифест Николая II от 17 октября 1905 года?",
         ["Манифест об усовершенствовании государственного порядка", "Манифест о вольности дворянства", "Акт о престолонаследии", "Декрет о мире"], 0,
         "Манифест обещал гражданские свободы и создание законодательной Государственной думы."),
        ("Кто возглавлял Совет министров и проводил аграрную реформу в начале XX века?",
         ["П. А. Столыпин", "С. Ю. Витте", "Г. Е. Распутин", "А. Ф. Керенский"], 0,
         "Столыпинская аграрная реформа началась в 1906 году и поощряла выход крестьян из общины."),
        ("Как назывался парламент Российской империи, созданный после революции 1905 года?",
         ["Государственная дума", "Сенат", "Земский собор", "Верховный совет"], 0,
         "Первая Государственная дума начала работу в 1906 году."),
        ("В каком году Россия вступила в Первую мировую войну?",
         ["1914", "1912", "1916", "1917"], 0,
         "Россия вступила в войну летом 1914 года на стороне Антанты."),
    ],
    "Революции и Гражданская война": [
        ("В каком году произошла Февральская революция в России?",
         ["1917", "1905", "1914", "1922"], 0,
         "Февральская революция 1917 года привела к отречению Николая II."),
        ("Какой орган власти сформировался после Февральской революции наряду с Советами?",
         ["Временное правительство", "Государственный совет", "Земский собор", "Совет Федерации"], 0,
         "После падения монархии возникло двоевластие Временного правительства и Советов."),
        ("Какая партия пришла к власти в результате Октябрьской революции 1917 года?",
         ["Большевики", "Кадеты", "Эсеры", "Меньшевики"], 0,
         "Большевики во главе с В. И. Лениным установили контроль над властью в Петрограде."),
        ("Какой договор вывел Советскую Россию из Первой мировой войны?",
         ["Брестский мир", "Версальский договор", "Парижский мир", "Ништадтский мир"], 0,
         "Брестский мир был заключён с Центральными державами в марте 1918 года."),
        ("Какие стороны противостояли друг другу в Гражданской войне?",
         ["Красные и белые", "Антанта и Тройственный союз", "Спарта и Афины", "Север и Юг США"], 0,
         "Основными противоборствующими силами были красные и белые; участвовали также другие движения и иностранные силы."),
    ],
}

# Темы из Google-таблицы добавляются сюда в рантайме
EXTRA_QUESTIONS = {}

EXAM_SIZE = 5


def get_all_questions():
    merged = {k: list(v) for k, v in QUESTIONS.items()}
    for topic, qs in EXTRA_QUESTIONS.items():
        merged.setdefault(topic, []).extend(qs)
    return merged


def save_admin_questions():
    """Сохраняет текущую базу вопросов, включая изменения из админ-панели."""
    data = {}
    for topic, questions in QUESTIONS.items():
        data[topic] = [
            {"question": q[0], "options": q[1], "correct": q[2], "explanation": q[3]}
            for q in questions
        ]
    with open(ADMIN_QUESTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_admin_questions():
    """Восстанавливает сохранённую администратором базу при запуске."""
    global QUESTIONS
    try:
        with open(ADMIN_QUESTIONS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        restored = {}
        for topic, items in data.items():
            restored[topic] = [
                (item["question"], item["options"], int(item["correct"]), item.get("explanation", "—"))
                for item in items
            ]
        if restored:
            QUESTIONS = restored
            logger.info("Загружена база вопросов из %s", ADMIN_QUESTIONS_FILE)
    except FileNotFoundError:
        pass
    except Exception:
        logger.exception("Не удалось загрузить сохранённую базу вопросов")


def is_admin(update):
    return bool(update.effective_user and update.effective_user.id in ADMIN_IDS)


def admin_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Список вопросов", callback_data="admin:list")],
        [InlineKeyboardButton("➕ Добавить вопрос", callback_data="admin:add")],
        [InlineKeyboardButton("❌ Закрыть", callback_data="admin:close")],
    ])


def parse_admin_question(raw):
    parts = [part.strip() for part in raw.split("|")]
    if len(parts) != 8:
        raise ValueError("Нужно ровно 8 полей, разделённых символом |.")
    topic, question = parts[0], parts[1]
    options = parts[2:6]
    correct = int(parts[6]) - 1
    explanation = parts[7] or "—"
    if not topic or not question or not all(options) or correct not in range(4):
        raise ValueError("Проверь тему, вопрос, четыре варианта и номер ответа от 1 до 4.")
    return topic, (question, options, correct, explanation)


async def admins_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.message.reply_text("⛔ Доступ закрыт. Администратор не настроен или ваш Telegram ID не добавлен.")
        return
    await update.message.reply_text("🛠 Панель администратора\nВыберите действие:", reply_markup=admin_keyboard())


async def admin_text_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    state = ctx.user_data.get("admin_state")
    if not state:
        return
    if not is_admin(update):
        ctx.user_data.pop("admin_state", None)
        return
    try:
        topic, question = parse_admin_question(update.message.text)
        if state["action"] == "add":
            QUESTIONS.setdefault(topic, []).append(question)
            answer = "✅ Вопрос добавлен."
        else:
            old_topic, index = state["topic"], state["index"]
            QUESTIONS[old_topic].pop(index)
            if not QUESTIONS[old_topic]:
                del QUESTIONS[old_topic]
            QUESTIONS.setdefault(topic, []).append(question)
            answer = "✅ Вопрос изменён."
        save_admin_questions()
        ctx.user_data.pop("admin_state", None)
        await update.message.reply_text(answer, reply_markup=admin_keyboard())
    except Exception as e:
        await update.message.reply_text(f"Не получилось сохранить: {e}\nОтправьте данные ещё раз в указанном формате.")


def load_questions_from_sheet():
    """Загружает вопросы из опубликованной Google-таблицы (CSV)."""
    if not GOOGLE_SHEET_URL:
        return
    try:
        with urllib.request.urlopen(GOOGLE_SHEET_URL, timeout=15) as resp:
            text = resp.read().decode("utf-8")
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        if not rows:
            return
        # Пропускаем заголовок, если он есть
        start = 1 if any(h in ("Тема", "тема", "Topic") for h in rows[0]) else 0
        new = {}
        for r in rows[start:]:
            if len(r) < 8 or not r[0].strip():
                continue
            topic = r[0].strip()
            question = r[1].strip()
            options = [r[2].strip(), r[3].strip(), r[4].strip(), r[5].strip()]
            try:
                correct = int(r[6].strip()) - 1  # в таблице номер с 1
            except ValueError:
                continue
            if not (0 <= correct < 4) or not all(options):
                continue
            explanation = r[7].strip() if len(r) > 7 else "—"
            new.setdefault(topic, []).append((question, options, correct, explanation))
        EXTRA_QUESTIONS.clear()
        EXTRA_QUESTIONS.update(new)
        total = sum(len(v) for v in new.values())
        logger.info("Загружено %d вопросов из Google-таблицы (%d тем)", total, len(new))
    except Exception as e:
        logger.warning("Не удалось загрузить вопросы из таблицы: %s", e)


def sheet_refresh_loop():
    while True:
        load_questions_from_sheet()
        time.sleep(SHEET_REFRESH_MIN * 60)


# ------------------- UI -------------------

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📚 Тренировка по темам", callback_data="mode:train")],
        [InlineKeyboardButton("📝 Контрольная работа", callback_data="mode:exam")],
        [InlineKeyboardButton("📊 Статистика", callback_data="stats")],
        [InlineKeyboardButton("❓ Помощь", callback_data="help")],
    ])


def topics_keyboard():
    merged = get_all_questions()
    kb = [[InlineKeyboardButton(f"{t} ({len(merged[t])})", callback_data=f"topic:{t}")]
          for t in sorted(merged)]
    kb.append([InlineKeyboardButton("⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(kb)


def question_keyboard(q):
    order = list(range(len(q[1])))
    random.shuffle(order)
    kb = [[InlineKeyboardButton(q[1][oi], callback_data=f"ans:{oi}")] for oi in order]
    return InlineKeyboardMarkup(kb)


# ------------------- handlers -------------------

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    merged = get_all_questions()
    total = sum(len(v) for v in merged.values())
    text = (f"Привет! 👋 Я бот для подготовки к самостоятельным и контрольным по истории.\n\n"
            f"В базе сейчас *{total} вопросов* по {len(merged)} темам.\n\n"
            "📚 *Тренировка* — тема и вопросы в своём темпе.\n"
            "📝 *Контрольная* — 5 случайных вопросов из всех тем.\n"
            "📊 *Статистика* — твой прогресс.\n\n"
            "Выбирай режим:")
    msg = update.message or update.callback_query.message
    await msg.reply_text(text, reply_markup=main_menu_keyboard(), parse_mode="Markdown")


async def help_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Команды:*\n"
        "/start — меню\n/topics — темы тренировки\n/exam — контрольная\n"
        "/stats — статистика\n/reload — обновить вопросы из Google-таблицы\n/cancel — прервать тест\n\n"
        "Добавлять вопросы можно прямо в Google-таблицу — бот подхватит их за 30 минут "
        "(или сразу после /reload).", parse_mode="Markdown")


async def stats_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    st = ctx.user_data.get("stats", {"done": 0, "correct": 0})
    pct = (st["correct"] / st["done"] * 100) if st["done"] else 0
    await update.message.reply_text(
        f"📊 *Твоя статистика*\n\nОтвечено вопросов: {st['done']}\n"
        f"Верных ответов: {st['correct']} ({pct:.0f}%)",
        parse_mode="Markdown")


async def reload_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    load_questions_from_sheet()
    total = sum(len(v) for v in EXTRA_QUESTIONS.values())
    await update.message.reply_text(
        f"✅ Вопросы из таблицы обновлены. Загружено: {total} вопросов.")


async def topics_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Выбери тему для тренировки:", reply_markup=topics_keyboard())


async def exam_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await start_quiz(update.message, ctx, topic=None)


async def cancel_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.pop("quiz", None)
    await update.message.reply_text("Тест прерван. Меню:", reply_markup=main_menu_keyboard())


async def button_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data

    if data.startswith("admin:"):
        if not is_admin(update):
            await q.answer("Доступ запрещён.", show_alert=True)
            return
        action = data.split(":")
        if action[1] == "close":
            await q.message.reply_text("Панель закрыта.")
        elif action[1] == "add":
            ctx.user_data["admin_state"] = {"action": "add"}
            await q.message.reply_text(
                "Отправьте одну строку в формате:\\n"
                "Тема | Вопрос | Вариант 1 | Вариант 2 | Вариант 3 | Вариант 4 | Правильный (1-4) | Пояснение")
        elif action[1] == "list":
            rows = []
            for topic, questions in QUESTIONS.items():
                rows.append([InlineKeyboardButton(f"📚 {topic} ({len(questions)})", callback_data="admin:list")])
                for i, item in enumerate(questions):
                    label = item[0][:42] + ("…" if len(item[0]) > 42 else "")
                    rows.append([
                        InlineKeyboardButton("✏️ " + label, callback_data=f"admin:edit:{topic}:{i}"),
                        InlineKeyboardButton("🗑", callback_data=f"admin:delete:{topic}:{i}")
                    ])
            rows.append([InlineKeyboardButton("⬅️ В панель", callback_data="admin:home")])
            await q.message.reply_text("Вопросы базы. Нажмите ✏️ для изменения или 🗑 для удаления:",
                                       reply_markup=InlineKeyboardMarkup(rows))
        elif action[1] == "home":
            await q.message.reply_text("🛠 Панель администратора:", reply_markup=admin_keyboard())
        elif action[1] == "edit":
            topic, index = action[2], int(action[3])
            ctx.user_data["admin_state"] = {"action": "edit", "topic": topic, "index": index}
            await q.message.reply_text(
                "Отправьте обновлённый вопрос целиком в формате:\\n"
                "Тема | Вопрос | Вариант 1 | Вариант 2 | Вариант 3 | Вариант 4 | Правильный (1-4) | Пояснение")
        elif action[1] == "delete":
            topic, index = action[2], int(action[3])
            if topic in QUESTIONS and 0 <= index < len(QUESTIONS[topic]):
                QUESTIONS[topic].pop(index)
                if not QUESTIONS[topic]:
                    del QUESTIONS[topic]
                save_admin_questions()
            await q.message.reply_text("🗑 Вопрос удалён.", reply_markup=admin_keyboard())
        return

    if data == "help":
        await q.message.reply_text(
            "После каждого ответа я показываю пояснение. В контрольной ответ нельзя изменить. Удачи! 🍀")
        return
    if data == "back":
        await q.message.reply_text("Главное меню:", reply_markup=main_menu_keyboard())
        return
    if data == "stats":
        await stats_cmd(update, ctx)
        return
    if data == "mode:train":
        await q.message.reply_text("Выбери тему:", reply_markup=topics_keyboard())
        return
    if data == "mode:exam":
        await start_quiz(q, ctx, topic=None)
        return
    if data.startswith("topic:"):
        await start_quiz(q, ctx, topic=data.split(":", 1)[1])
        return
    if data.startswith("ans:"):
        await handle_answer(q, ctx)
        return


async def start_quiz(query, ctx, topic=None):
    merged = get_all_questions()
    if topic:
        qs = [(topic, q) for q in merged[topic][:]]
        random.shuffle(qs)
    else:
        all_qs = [(t, q) for t, lst in merged.items() for q in lst]
        random.shuffle(all_qs)
        qs = all_qs[:EXAM_SIZE]
    ctx.user_data["quiz"] = {"questions": qs, "current": 0, "score": 0,
                             "exam_mode": topic is None}
    if not topic:
        await ctx.application.bot.send_message(
            chat_id=query.message.chat_id,
            text=f"⚠️ *Контрольная началась!* {EXAM_SIZE} случайных вопросов. Ответы неизменяемы. Удачи!",
            parse_mode="Markdown")
    await send_question(query, ctx)


async def send_question(query, ctx):
    quiz = ctx.user_data["quiz"]
    i = quiz["current"]
    if i >= len(quiz["questions"]):
        await finish_quiz(query, ctx)
        return
    topic_name, q = quiz["questions"][i]
    kb = question_keyboard(q)
    header = f"Вопрос {i+1} из {len(quiz['questions'])}  |  Тема: {topic_name}\n\n"
    await query.message.reply_text(header + q[0], reply_markup=kb)


async def handle_answer(query, ctx):
    _, oi_str = query.data.split(":")
    quiz = ctx.user_data.get("quiz")
    if not quiz:
        await query.answer("Нет активного теста.")
        return
    await query.answer()

    i = quiz["current"]
    topic_name, q = quiz["questions"][i]
    chosen = int(oi_str)
    correct = q[2]

    st = ctx.user_data.setdefault("stats", {"done": 0, "correct": 0})
    st["done"] += 1

    if chosen == correct:
        quiz["score"] += 1
        st["correct"] += 1
        verdict = "✅ Верно!"
    else:
        verdict = f"❌ Неверно. Правильный ответ: {q[1][correct]}"

    await query.message.reply_text(f"{verdict}\n\n💡 *Пояснение:* {q[3]}", parse_mode="Markdown")
    quiz["current"] += 1
    if quiz["current"] < len(quiz["questions"]):
        await send_question(query, ctx)
    else:
        await finish_quiz(query, ctx)


async def finish_quiz(query, ctx):
    quiz = ctx.user_data.get("quiz", {})
    total = len(quiz.get("questions", []))
    score = quiz.get("score", 0)
    if total == 0:
        return
    pct = score / total * 100
    if pct >= 90:
        mark, emoji = "5 — отлично", "🏆"
    elif pct >= 75:
        mark, emoji = "4 — хорошо", "🎉"
    elif pct >= 60:
        mark, emoji = "3 — удовлетворительно", "🙂"
    else:
        mark, emoji = "2 — подготовься ещё", "📖"

    mode = "Контрольная завершена" if quiz.get("exam_mode") else "Тренировка завершена"

    await query.message.reply_text(
        f"{emoji} *{mode}*\n\nРезультат: {score} из {total} ({pct:.0f}%)\n"
        f"Оценка: {mark}\n\nЕщё раз?", parse_mode="Markdown")
    await query.message.reply_text("Главное меню:", reply_markup=main_menu_keyboard())
    ctx.user_data.pop("quiz", None)


def main():
    load_admin_questions()
    load_questions_from_sheet()
    if GOOGLE_SHEET_URL:
        threading.Thread(target=sheet_refresh_loop, daemon=True).start()

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("topics", topics_cmd))
    app.add_handler(CommandHandler("exam", exam_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("reload", reload_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd))
    app.add_handler(CommandHandler("admins2905", admins_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, admin_text_handler))
    print("Бот запущен!")
    app.run_polling()


if __name__ == "__main__":
    main()
