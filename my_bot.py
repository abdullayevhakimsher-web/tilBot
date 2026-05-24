import asyncio
import sqlite3
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.exceptions import TelegramBadRequest

# 🛑 SOZLAMALAR
BOT_TOKEN = "7522116504:AAG73APx5X3Ut9IpCtSVRqAgn8PEUhNEbAo"
ADMIN_ID = 6636951596  # 👈 O'zingizning Telegram ID raqamingiz

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# --- DATABASES ---
def init_db():
    conn = sqlite3.connect("tilshunos.db")
    cursor = conn.cursor()
    # Foydalanuvchilar
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            fullname TEXT,
            phone TEXT,
            selected_lang TEXT,
            current_lesson INTEGER DEFAULT 1
        )
    """)
    # Darslar
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lang TEXT,
            lesson_num INTEGER,
            content TEXT,
            audio_file_id TEXT,
            exam_question TEXT,
            exam_answer TEXT
        )
    """)
    conn.commit()
    conn.close()

# --- BAZA FUNKSIYALARI ---
def add_user(user_id, fullname, phone):
    conn = sqlite3.connect("tilshunos.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, fullname, phone) VALUES (?, ?, ?)", (user_id, fullname, phone))
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect("tilshunos.db")
    cursor = conn.cursor()
    cursor.execute("SELECT fullname, selected_lang, current_lesson FROM users WHERE user_id = ?", (user_id,))
    res = cursor.fetchone()
    conn.close()
    return res

def update_user_lang(user_id, lang):
    conn = sqlite3.connect("tilshunos.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET selected_lang = ?, current_lesson = 1 WHERE user_id = ?", (lang, user_id))
    conn.commit()
    conn.close()

def update_user_lesson(user_id, lesson):
    conn = sqlite3.connect("tilshunos.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET current_lesson = ? WHERE user_id = ?", (lesson, user_id))
    conn.commit()
    conn.close()

def add_lesson_to_db(lang, lesson_num, content, audio_id, exam_q, exam_a):
    conn = sqlite3.connect("tilshunos.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM lessons WHERE lang = ? AND lesson_num = ?", (lang, lesson_num))
    cursor.execute("""
        INSERT INTO lessons (lang, lesson_num, content, audio_file_id, exam_question, exam_answer) 
        VALUES (?, ?, ?, ?, ?, ?)
    """, (lang, lesson_num, content, audio_id, exam_q, exam_a))
    conn.commit()
    conn.close()

def get_lesson_from_db(lang, lesson_num):
    conn = sqlite3.connect("tilshunos.db")
    cursor = conn.cursor()
    cursor.execute("SELECT content, audio_file_id, exam_question, exam_answer FROM lessons WHERE lang = ? AND lesson_num = ?", (lang, lesson_num))
    res = cursor.fetchone()
    conn.close()
    return res

# --- STATE'LAR ---
class RegisterStates(StatesGroup):
    get_name = State()
    get_phone = State()

class BotStates(StatesGroup):
    choosing_lang = State()
    learning = State()
    in_exam = State()

class AdminStates(StatesGroup):
    choosing_lang = State()
    writing_lesson_num = State()
    writing_content = State()
    sending_audio = State()
    writing_exam_q = State()
    writing_exam_a = State()

# --- KEYBOARDS ---
def phone_keyboard():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]], resize_keyboard=True)

def lang_keyboard():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="🇬🇧 Ingliz tili"), KeyboardButton(text="🇩🇪 Nemis tili")],
        [KeyboardButton(text="🇹🇷 Turk tili")]
    ], resize_keyboard=True)

def lesson_keyboard():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="📝 Ushbu dars imtihonini topshirish")],
        [KeyboardButton(text="🔄 Tilni o'zgartirish")]
    ], resize_keyboard=True)

def admin_keyboard():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="➕ Yangi dars va Imtihon qo'shish")],
        [KeyboardButton(text="📊 Foydalanuvchilar soni")]
    ], resize_keyboard=True)


# --- FOYDALANUVCHI TIZIMI ---
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    init_db()
    user = get_user(message.from_user.id)
    if user:
        await message.answer(f"Xush kelibsiz, {user[0]}! O'rganmoqchi bo'lgan tilingizni tanlang:", reply_markup=lang_keyboard())
        await state.set_state(BotStates.choosing_lang)
    else:
        await message.answer("Assalomu alaykum! Botdan foydalanish uchun ro'yxatdan o'ting.\n\nIsm va familiyangizni kiriting:")
        await state.set_state(RegisterStates.get_name)

@dp.message(RegisterStates.get_name)
async def process_name(message: Message, state: FSMContext):
    await state.update_data(fullname=message.text)
    await message.answer("Rahmat! Endi pastdagi tugmani bosib telefoningizni yuboring:", reply_markup=phone_keyboard())
    await state.set_state(RegisterStates.get_phone)

@dp.message(RegisterStates.get_phone, F.contact)
async def process_phone(message: Message, state: FSMContext):
    data = await state.get_data()
    add_user(message.from_user.id, data['fullname'], message.contact.phone_number)
    await message.answer("🎉 Ro'yxatdan o'tdingiz! Tilni tanlang:", reply_markup=lang_keyboard())
    await state.set_state(BotStates.choosing_lang)

async def send_lesson_with_audio(chat_id, lang, lesson_num, state: FSMContext):
    """Dars matni va audiosini birga yuboruvchi va ularning ID sini statega saqlovchi funksiya"""
    lesson_data = get_lesson_from_db(lang, lesson_num)
    if lesson_data:
        content, audio_id, _, _ = lesson_data
        
        msg_ids = []
        
        msg_text = await bot.send_message(chat_id=chat_id, text=f"📚 {lesson_num}-Dars matni:\n\n{content}", reply_markup=lesson_keyboard())
        msg_ids.append(msg_text.message_id)
        
        if audio_id:
            msg_audio = await bot.send_audio(chat_id=chat_id, audio=audio_id, caption=f"🎧 {lesson_num}-darsning to'g'ri talaffuzi (Audio)")
            msg_ids.append(msg_audio.message_id)
            
        await state.update_data(lessons_msg_ids=msg_ids)
    else:
        await bot.send_message(chat_id=chat_id, text="Bu dars hali admin tomonidan yuklanmagan.")

@dp.message(BotStates.choosing_lang)
async def process_lang(message: Message, state: FSMContext):
    lang_mapping = {"🇬🇧 Ingliz tili": "Ingliz tili", "🇩🇪 Nemis tili": "Nemis tili", "🇹🇷 Turk tili": "Turk tili"}
    if message.text in lang_mapping:
        selected_lang = lang_mapping[message.text]
        update_user_lang(message.from_user.id, selected_lang)
        await message.answer(f"Siz {selected_lang} kursini tanladingiz!")
        await send_lesson_with_audio(message.chat.id, selected_lang, 1, state)
        await state.set_state(BotStates.learning)

@dp.message(BotStates.learning, F.text == "📝 Ushbu dars imtihonini topshirish")
async def start_lesson_exam(message: Message, state: FSMContext):
    user_id = message.from_user.id
    user = get_user(user_id)
    if not user or not user[1]:
        await message.answer("Xatolik: Profil topilmadi yoki til tanlanmagan.")
        return
        
    lang, lesson_num = user[1], user[2]
    lesson_data = get_lesson_from_db(lang, lesson_num)
    
    if lesson_data and lesson_data[2]:
        state_data = await state.get_data()
        old_msg_ids = state_data.get("lessons_msg_ids", [])
        
        old_msg_ids.append(message.message_id) 
        
        for msg_id in old_msg_ids:
            try:
                await bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
            except TelegramBadRequest:
                pass
                
        question = lesson_data[2]
        await message.answer(f"📋 {lesson_num}-Dars imtihoni.\n\n❓ Savol: {question}", reply_markup=ReplyKeyboardRemove())
        await state.set_state(BotStates.in_exam)
    else:
        await message.answer("Ushbu dars imtihoni hali tayyor emas.")

@dp.message(BotStates.in_exam)
async def check_lesson_exam(message: Message, state: FSMContext):
    user_id = message.from_user.id
    user = get_user(user_id)
    if not user:
        await state.set_state(BotStates.choosing_lang)
        return
        
    lang, lesson_num = user[1], user[2]
    lesson_data = get_lesson_from_db(lang, lesson_num)
    
    if not lesson_data:
        await message.answer("Dars ma'lumotlari topilmadi.")
        await state.set_state(BotStates.learning)
        return
        
    correct_answer = lesson_data[3]
    
    if message.text.strip().lower() == correct_answer.strip().lower():
        next_num = lesson_num + 1
        update_user_lesson(user_id, next_num)
        await message.answer(f"🏆 To'g'ri! Siz {lesson_num}-darsdan o'tdingiz!")
        await send_lesson_with_audio(message.chat.id, lang, next_num, state)
        await state.set_state(BotStates.learning)
    else:
        await message.answer(f"❌ Noto'g'ri javob! {lesson_num}-darsni qayta tinglang va o'qing.", reply_markup=lesson_keyboard())
        await send_lesson_with_audio(message.chat.id, lang, lesson_num, state)
        await state.set_state(BotStates.learning)

@dp.message(F.text == "🔄 Tilni o'zgartirish")
async def change_lang(message: Message, state: FSMContext):
    await message.answer("Yangi tilni tanlang:", reply_markup=lang_keyboard())
    await state.set_state(BotStates.choosing_lang)


# --- ADMIN PANEL ---
@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id == ADMIN_ID:
        await message.answer("👋 Xush kelibsiz Admin!", reply_markup=admin_keyboard())

@dp.message(F.text == "📊 Foydalanuvchilar soni")
async def admin_count(message: Message):
    if message.from_user.id == ADMIN_ID:
        conn = sqlite3.connect("tilshunos.db")
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM users")
        count = cursor.fetchone()[0]
        conn.close()
        await message.answer(f"📊 Umumiy o'quvchilar soni: {count} ta")

@dp.message(F.text == "➕ Yangi dars va Imtihon qo'shish")
async def admin_add_lesson(message: Message, state: FSMContext):
    if message.from_user.id == ADMIN_ID:
        await message.answer("Qaysi tilga dars qo'shasiz? (Ingliz tili, Nemis tili, Turk tili deb aniq yozing):", reply_markup=ReplyKeyboardRemove())
        await state.set_state(AdminStates.choosing_lang)

@dp.message(AdminStates.choosing_lang)
async def admin_save_lang(message: Message, state: FSMContext):
    if message.text in ["Ingliz tili", "Nemis tili", "Turk tili"]:
        await state.update_data(admin_lang=message.text)
        await message.answer("Dars raqamini kiriting:")
        await state.set_state(AdminStates.writing_lesson_num)
    else:
        await message.answer("Iltimos, pastdagi tillardan birini to'g'ri yozing.")

@dp.message(AdminStates.writing_lesson_num)
async def admin_save_num(message: Message, state: FSMContext):
    if message.text.isdigit():
        await state.update_data(admin_num=int(message.text))
        await message.answer("Dars matnini (So'zlarni) kiriting:")
        await state.set_state(AdminStates.writing_content)
    else:
        await message.answer("Dars raqami faqat raqamlardan iborat bo'lishi kerak!")

@dp.message(AdminStates.writing_content)
async def admin_save_content(message: Message, state: FSMContext):
    await state.update_data(admin_content=message.text)
    await message.answer("🎤 Endi ushbu dars uchun Audio fayl yoki Ovozli xabar (Voice) yuboring:")
    await state.set_state(AdminStates.sending_audio)

@dp.message(AdminStates.sending_audio, (F.audio) | (F.voice))
async def admin_save_audio(message: Message, state: FSMContext):
    file_id = message.audio.file_id if message.audio else message.voice.file_id
    await state.update_data(admin_audio=file_id)
    await message.answer("Ushbu dars uchun imtihon SAVOLINI kiriting:")
    await state.set_state(AdminStates.writing_exam_q)

@dp.message(AdminStates.writing_exam_q)
async def admin_save_exam_q(message: Message, state: FSMContext):
    await state.update_data(admin_exam_q=message.text)
    await message.answer("Imtihon savolining TO'G'RI JAVOBINI kiriting:")
    await state.set_state(AdminStates.writing_exam_a)

@dp.message(AdminStates.writing_exam_a)
async def admin_save_exam_a(message: Message, state: FSMContext):
    data = await state.get_data()
    add_lesson_to_db(data['admin_lang'], data['admin_num'], data['admin_content'], data['admin_audio'], data['admin_exam_q'], message.text)
    await message.answer(f"✅ {data['admin_num']}-dars (Matn + Audio + Imtihon) muvaffaqiyatli saqlandi!", reply_markup=admin_keyboard())
    await state.clear()

async def main():
    init_db()  # Baza har doim startda tekshiriladi
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())