# language: Python, file: bot.py, runtime: 3.11, target: Render
import asyncio
import logging
import os
import sqlite3
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬ_СВОЙ_ТОКЕН")
DB_PATH = "dating.db"

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            name TEXT,
            age INTEGER,
            city TEXT,
            about TEXT,
            photo_id TEXT,
            gender TEXT,
            looking_for TEXT,
            active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_id INTEGER,
            to_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(from_id, to_id)
        );
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user1 INTEGER,
            user2 INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user1, user2)
        );
    """)
    conn.commit()
    conn.close()


class Reg(StatesGroup):
    name = State()
    age = State()
    city = State()
    about = State()
    photo = State()
    gender = State()
    looking = State()


def main_kb():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="👤 Моя анкета"), KeyboardButton(text="🔍 Смотреть анкеты")],
        [KeyboardButton(text="❤️ Мои мэтчи"), KeyboardButton(text="✏️ Редактировать")],
    ], resize_keyboard=True)


def gender_kb():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="👨 Парень"), KeyboardButton(text="👩 Девушка")],
    ], resize_keyboard=True, one_time_keyboard=True)


def looking_kb():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="👨 Парней"), KeyboardButton(text="👩 Девушек")],
        [KeyboardButton(text="🌍 Всех")],
    ], resize_keyboard=True, one_time_keyboard=True)


def like_kb(target_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❤️ Лайк", callback_data=f"like:{target_id}"),
         InlineKeyboardButton(text="👎 Дальше", callback_data="skip")],
    ])


def get_user(user_id):
    conn = db()
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def save_user(user_id, data):
    conn = db()
    fields = ", ".join(f"{k} = ?" for k in data)
    values = list(data.values()) + [user_id]
    conn.execute(f"UPDATE users SET {fields} WHERE user_id = ?", values)
    conn.commit()
    conn.close()


def create_user(user_id, username):
    conn = db()
    conn.execute(
        "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
        (user_id, username),
    )
    conn.commit()
    conn.close()


def get_next_profile(user_id):
    conn = db()
    me = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not me:
        conn.close()
        return None
    gender_filter = ""
    params = [user_id, user_id]
    if me["looking_for"] == "male":
        gender_filter = "AND gender = 'male'"
    elif me["looking_for"] == "female":
        gender_filter = "AND gender = 'female'"
    row = conn.execute(f"""
        SELECT * FROM users
        WHERE user_id != ? AND active = 1 AND name IS NOT NULL
        {gender_filter}
        AND user_id NOT IN (SELECT to_id FROM likes WHERE from_id = ?)
        ORDER BY RANDOM() LIMIT 1
    """, params).fetchone()
    conn.close()
    return dict(row) if row else None


def format_profile(u):
    text = f"<b>{u['name']}, {u['age']}</b>\n"
    text += f"📍 {u['city']}\n\n"
    if u["about"]:
        text += f"{u['about']}\n"
    return text


@dp.message(Command("start"))
async def cmd_start(msg: Message, state: FSMContext):
    create_user(msg.from_user.id, msg.from_user.username or "")
    u = get_user(msg.from_user.id)
    if u and u["name"]:
        await msg.answer("С возвращением! Выбери действие:", reply_markup=main_kb())
    else:
        await msg.answer(
            "Привет! Это бот знакомств.\nДавай создадим анкету.\n\nКак тебя зовут?",
            reply_markup=ReplyKeyboardRemove(),
        )
        await state.set_state(Reg.name)


@dp.message(Reg.name)
async def reg_name(msg: Message, state: FSMContext):
    if len(msg.text) > 30:
        await msg.answer("Слишком длинное имя. Максимум 30 символов.")
        return
    await state.update_data(name=msg.text)
    await msg.answer("Сколько тебе лет? (только число)")
    await state.set_state(Reg.age)


@dp.message(Reg.age)
async def reg_age(msg: Message, state: FSMContext):
    try:
        age = int(msg.text)
        if age < 18 or age > 99:
            await msg.answer("Возраст должен быть от 18 до 99.")
            return
    except ValueError:
        await msg.answer("Введи число.")
        return
    await state.update_data(age=age)
    await msg.answer("Из какого ты города?")
    await state.set_state(Reg.city)


@dp.message(Reg.city)
async def reg_city(msg: Message, state: FSMContext):
    await state.update_data(city=msg.text)
    await msg.answer("Расскажи о себе (или напиши «-», чтобы пропустить).")
    await state.set_state(Reg.about)


@dp.message(Reg.about)
async def reg_about(msg: Message, state: FSMContext):
    about = "" if msg.text == "-" else msg.text
    await state.update_data(about=about)
    await msg.answer("Отправь своё фото (или напиши «-», чтобы без фото).")
    await state.set_state(Reg.photo)


@dp.message(Reg.photo)
async def reg_photo(msg: Message, state: FSMContext):
    photo_id = ""
    if msg.photo:
        photo_id = msg.photo[-1].file_id
    await state.update_data(photo=photo_id)
    await msg.answer("Твой пол:", reply_markup=gender_kb())
    await state.set_state(Reg.gender)


@dp.message(Reg.gender)
async def reg_gender(msg: Message, state: FSMContext):
    if "Парень" in msg.text:
        gender = "male"
    elif "Девушка" in msg.text:
        gender = "female"
    else:
        await msg.answer("Выбери из кнопок.")
        return
    await state.update_data(gender=gender)
    await msg.answer("Кого ищешь?", reply_markup=looking_kb())
    await state.set_state(Reg.looking)


@dp.message(Reg.looking)
async def reg_looking(msg: Message, state: FSMContext):
    if "Парней" in msg.text:
        looking = "male"
    elif "Девушек" in msg.text:
        looking = "female"
    else:
        looking = "all"
    data = await state.get_data()
    save_user(msg.from_user.id, {
        "name": data["name"],
        "age": data["age"],
        "city": data["city"],
        "about": data["about"],
        "photo_id": data["photo"],
        "gender": data["gender"],
        "looking_for": looking,
        "active": 1,
    })
    await state.clear()
    await msg.answer("Анкета создана! Теперь можешь смотреть другие.", reply_markup=main_kb())


@dp.message(F.text == "👤 Моя анкета")
async def my_profile(msg: Message):
    u = get_user(msg.from_user.id)
    if not u or not u["name"]:
        await msg.answer("Анкеты нет. Напиши /start")
        return
    text = format_profile(u)
    if u["photo_id"]:
        await msg.answer_photo(u["photo_id"], caption=text)
    else:
        await msg.answer(text)


@dp.message(F.text == "🔍 Смотреть анкеты")
async def browse(msg: Message):
    u = get_user(msg.from_user.id)
    if not u or not u["name"]:
        await msg.answer("Сначала создай анкету. /start")
        return
    target = get_next_profile(msg.from_user.id)
    if not target:
        await msg.answer("Анкеты закончились. Загляни позже.")
        return
    text = format_profile(target)
    kb = like_kb(target["user_id"])
    if target["photo_id"]:
        await msg.answer_photo(target["photo_id"], caption=text, reply_markup=kb)
    else:
        await msg.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("like:"))
async def like_handler(call: CallbackQuery):
    target_id = int(call.data.split(":")[1])
    my_id = call.from_user.id

    conn = db()
    conn.execute("INSERT OR IGNORE INTO likes (from_id, to_id) VALUES (?, ?)", (my_id, target_id))
    conn.commit()

    mutual = conn.execute(
        "SELECT 1 FROM likes WHERE from_id = ? AND to_id = ?", (target_id, my_id)
    ).fetchone()

    if mutual:
        u1, u2 = sorted([my_id, target_id])
        conn.execute("INSERT OR IGNORE INTO matches (user1, user2) VALUES (?, ?)", (u1, u2))
        conn.commit()
        target = get_user(target_id)
        my = get_user(my_id)
        await call.message.answer(f"🎉 Взаимно! Ты и <b>{target['name']}</b> понравились друг другу.")
        try:
            await bot.send_message(
                target_id,
                f"🎉 У тебя мэтч с <b>{my['name']}</b>! Напиши: @{my['username'] or 'скрыт'}",
            )
        except Exception:
            pass
    conn.close()

    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("❤️ Лайк отправлен")

    next_t = get_next_profile(my_id)
    if next_t:
        text = format_profile(next_t)
        kb = like_kb(next_t["user_id"])
        if next_t["photo_id"]:
            await call.message.answer_photo(next_t["photo_id"], caption=text, reply_markup=kb)
        else:
            await call.message.answer(text, reply_markup=kb)
    else:
        await call.message.answer("Анкеты закончились.")


@dp.callback_query(F.data == "skip")
async def skip_handler(call: CallbackQuery):
    my_id = call.from_user.id
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Пропущено")
    next_t = get_next_profile(my_id)
    if next_t:
        text = format_profile(next_t)
        kb = like_kb(next_t["user_id"])
        if next_t["photo_id"]:
            await call.message.answer_photo(next_t["photo_id"], caption=text, reply_markup=kb)
        else:
            await call.message.answer(text, reply_markup=kb)
    else:
        await call.message.answer("Анкеты закончились.")


@dp.message(F.text == "❤️ Мои мэтчи")
async def my_matches(msg: Message):
    conn = db()
    rows = conn.execute("""
        SELECT u.* FROM matches m
        JOIN users u ON (u.user_id = m.user1 OR u.user_id = m.user2)
        WHERE (m.user1 = ? OR m.user2 = ?) AND u.user_id != ?
    """, (msg.from_user.id, msg.from_user.id, msg.from_user.id)).fetchall()
    conn.close()
    if not rows:
        await msg.answer("Пока нет мэтчей. Смотри анкеты!")
        return
    text = "<b>Твои мэтчи:</b>\n\n"
    for r in rows:
        text += f"• {r['name']}, {r['age']} — @{r['username'] or 'скрыт'}\n"
    await msg.answer(text)


@dp.message(F.text == "✏️ Редактировать")
async def edit_profile(msg: Message):
    await msg.answer("Редактирование пока в разработке. Напиши /start чтобы обновить анкету заново.")


async def main():
    init_db()
    logging.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
