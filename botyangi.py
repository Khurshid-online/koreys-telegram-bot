import os

import os

os.environ["BOT_TOKEN"] = "8599192099:AAEIXkOseEVvoKQyAmvNL8flHuI8edH0mQc"
os.environ["GSHEET_ID"] = "8116743164"
os.environ["WORKSHEET_NAME"] = "Лист1"
os.environ["GSHEET_JSON"] = "service_account.json"

import re
import asyncio
import logging
from datetime import datetime

import gspread
import phonenumbers
from google.oauth2.service_account import Credentials

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

# =========================
# CONFIG (ENV)
# =========================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GSHEET_JSON = os.getenv("GSHEET_JSON", "service_account.json").strip()
GSHEET_ID = os.getenv("GSHEET_ID", "").strip()
WORKSHEET_NAME = os.getenv("WORKSHEET_NAME", "Лист1").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN topilmadi. CMD: set BOT_TOKEN=YOUR_TOKEN")
if not GSHEET_ID:
    raise RuntimeError("GSHEET_ID topilmadi. CMD: set GSHEET_ID=YOUR_SHEET_ID")

# Adminlar
ADMIN_IDS = {6443212719, 8116743164}

# Profil link
PROFILE_URL = "https://t.me/koreys_tili_online_admin"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

# =========================
# STATES
# =========================
ASK_CONTACT, ASK_LEVEL = range(2)

# =========================
# UI
# =========================
LEVEL_KB = ReplyKeyboardMarkup(
    [["🔰 Noldan boshlaymiz"], ["📖 Avval o'qiganman"], ["🚀 O'rta darajadaman"]],
    resize_keyboard=True,
    one_time_keyboard=True,
)

PROFILE_BTN = InlineKeyboardMarkup(
    [[InlineKeyboardButton("✉️ Khurshid ustozga yozish", url=PROFILE_URL)]]
)

# Telefonni topish (ko‘p formatlarni qabul qiladi)
PHONE_RE = re.compile(r"(\+?\d[\d\s\-()]{7,}\d)")


# =========================
# HELPERS
# =========================
def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def clean(s: str) -> str:
    return (s or "").strip()


def parse_name_phone(text: str):
    """
    Qabul qiladi:
    - Otabek / 010 9900 9988
    - Otabek 010 9900 9988
    - Otabek: 01099009988
    - Otabek-01099009988
    - Otabek +998 90 990 0998
    """
    text = clean(text)
    m = PHONE_RE.search(text)
    if not m:
        return None, None

    phone = clean(m.group(1))

    # Telefonni olib tashlab, qolganini ism deb olamiz
    name_part = clean(text.replace(m.group(1), ""))
    name_part = re.sub(r"[\/:\-]+", " ", name_part)
    name_part = re.sub(r"\s+", " ", name_part).strip()

    if len(name_part) < 2:
        name_part = None

    return name_part, phone


def phone_to_country(phone_raw: str) -> str:
    """
    Telefon + bilan bo'lsa (masalan +82...), davlatni taxmin qiladi.
    + bo'lmasa Unknown.
    """
    try:
        p = re.sub(r"\s+", "", phone_raw)
        if not p.startswith("+"):
            return "Unknown"
        num = phonenumbers.parse(p, None)
        region = phonenumbers.region_code_for_number(num)
        return region or "Unknown"
    except Exception:
        return "Unknown"


def get_worksheet():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_file(GSHEET_JSON, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open_by_key(GSHEET_ID)
    return sh.worksheet(WORKSHEET_NAME)


def append_lead_to_sheet(row: list):
    ws = get_worksheet()
    ws.append_row(row, value_input_option="USER_ENTERED")


def get_all_user_ids_from_sheet() -> list[int]:
    """
    Headerda 'user_id' bo‘lishi shart.
    """
    ws = get_worksheet()
    rows = ws.get_all_records()
    ids = []
    for r in rows:
        uid = r.get("user_id")
        if uid is None or uid == "":
            continue
        try:
            ids.append(int(uid))
        except Exception:
            pass
    return sorted(set(ids))


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


# =========================
# BOT FLOW
# =========================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()

    # Reklama tracking: t.me/BOT?start=ig_01
    source = "direct"
    if context.args:
        source = clean(context.args[0])[:64]
    context.user_data["source"] = source

    msg = (
        "👋 안녕하세요! Koreys tili kursimizga xush kelibsiz 🇰🇷\n\n"
        "📞 Siz bilan qulay bog‘lanish uchun ismingiz va telefon raqamingizni yozib yuboring.\n\n"
        "(✅ Namuna: Otabek / 010 9900 9988)\n\n"
    )
    await update.message.reply_text(msg, reply_markup=ReplyKeyboardRemove())
    return ASK_CONTACT


async def contact_step(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    text = update.message.text or ""

    name, phone = parse_name_phone(text)
    if not phone:
        await update.message.reply_text(
            "❗ Iltimos, ism va raqamni birga yozing.\n\n"
            "✅ Namuna 1: Otabek / 010 9900 9988\n"
            "✅ Namuna 2: Otabek 010 9900 9988"
        )
        return ASK_CONTACT

    # Agar ism chiqmasa, Telegram profil ismini olamiz
    if not name:
        name = clean(user.full_name)

    context.user_data["name"] = name
    context.user_data["phone"] = phone

    await update.message.reply_text(
        "✅ Juda yaxshi!\n🇰🇷 Hozirda koreys tili darajangiz qanday? 👇",
        reply_markup=LEVEL_KB,
    )
    return ASK_LEVEL


async def level_step(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    level = clean(update.message.text)
    allowed = {"🔰 Noldan boshlaymiz", "📖 Avval o'qiganman", "🚀 O'rta darajadaman"}

    if level not in allowed:
        await update.message.reply_text("Iltimos, pastdagi tugmalardan birini tanlang 👇", reply_markup=LEVEL_KB)
        return ASK_LEVEL

    user = update.effective_user

    created_at = now_str()
    source = context.user_data.get("source", "direct")
    name = context.user_data.get("name", "")
    phone = context.user_data.get("phone", "")
    country = phone_to_country(phone)

    profile_name = clean(user.full_name)
    username = user.username or ""
    username_link = f"https://t.me/{username}" if username else ""

    user_id = str(user.id)
    language_code = getattr(user, "language_code", "") or ""

    # ✅ Google Sheets ga yozish
    try:
        append_lead_to_sheet([
            created_at,
            source,
            name,
            profile_name,
            phone,
            country,
            level,
            username,
            username_link,
            user_id,
            language_code,
        ])
    except Exception as e:
        logging.warning(f"Google Sheets yozishda xato: {e}")

    # ✅ Adminlarga yuborish
    lead_text = (
        "🆕 Yangi lead!\n\n"
        f"🕒 {created_at}\n"
        f"📌 Source: {source}\n"
        f"👤 Ism (lead): {name}\n"
        f"👤 Profil nomi: {profile_name}\n"
        f"☎️ Telefon: {phone}\n"
        f"🌍 Country: {country}\n"
        f"📚 Daraja: {level}\n"
        f"🔗 Username: @{username}" if username else "🔗 Username: (yo'q)"
    )

    # Yuqoridagi stringda shartli bo'lak borligi uchun qo'shimcha qilib yuboramiz:
    lead_text += (
        f"\n🆔 user_id: {user_id}\n"
        f"🌐 language_code: {language_code}\n"
        f"🔗 Link: {username_link}" if username_link else ""
    )

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(chat_id=admin_id, text=lead_text)
        except Exception as e:
            logging.warning(f"Adminga yuborishda xato: {admin_id} | {e}")

    # ✅ Userga yakuniy xabar
    final_msg = (
        "🎉 Ajoyib !\n"
        "💬 Endi pastdagi tugma orqali Khurshid ustozning shaxsiy profiliga yozishingiz mumkin.\n"
        "📚 Sizga darajangizga mos kurs haqida batafsil ma’lumot beriladi."
    )
    await update.message.reply_text(final_msg, reply_markup=ReplyKeyboardRemove())
    await update.message.reply_text("👇 Ustozga yozish:", reply_markup=PROFILE_BTN)

    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("❌ Bekor qilindi. Qayta boshlash uchun /start bosing.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# =========================
# ADMIN COMMANDS
# =========================
async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /broadcast matn...
    Sheetdagi barcha user_id ga yuboradi (faqat admin).
    """
    user = update.effective_user
    if not is_admin(user.id):
        return

    if not context.args:
        await update.message.reply_text("❗ Ishlatish:\n/broadcast Xabaringiz...")
        return

    message_text = " ".join(context.args)

    try:
        user_ids = get_all_user_ids_from_sheet()
    except Exception as e:
        await update.message.reply_text(f"❌ Sheetdan userlarni olishda xato: {e}")
        return

    if not user_ids:
        await update.message.reply_text("⚠️ Sheetda user_id topilmadi.")
        return

    sent, failed = 0, 0
    await update.message.reply_text(f"📢 {len(user_ids)} ta foydalanuvchiga yuborilmoqda...")

    for uid in user_ids:
        try:
            await context.bot.send_message(chat_id=uid, text=message_text)
            sent += 1
            await asyncio.sleep(0.06)  # flood limitdan himoya
        except Exception:
            failed += 1

    await update.message.reply_text(f"✅ Yuborildi: {sent}\n❌ Yuborilmadi (block/xato): {failed}")


async def send_one(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /send <user_id> <matn...>
    Bitta foydalanuvchiga botdan yozish (faqat admin).
    """
    user = update.effective_user
    if not is_admin(user.id):
        return

    if len(context.args) < 2:
        await update.message.reply_text("❗ Ishlatish:\n/send 123456789 Salom, sizga yordam kerakmi?")
        return

    try:
        uid = int(context.args[0])
    except Exception:
        await update.message.reply_text("❗ user_id noto‘g‘ri.")
        return

    text = " ".join(context.args[1:])

    try:
        await context.bot.send_message(chat_id=uid, text=text)
        await update.message.reply_text("✅ Yuborildi.")
    except Exception as e:
        await update.message.reply_text(f"❌ Yuborilmadi: {e}")


# =========================
# MAIN
# =========================
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            ASK_CONTACT: [MessageHandler(filters.TEXT & ~filters.COMMAND, contact_step)],
            ASK_LEVEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, level_step)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("send", send_one))
    app.add_handler(CommandHandler("cancel", cancel))

    logging.info("Bot ishga tushdi...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
