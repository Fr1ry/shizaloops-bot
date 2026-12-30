import asyncio
import json
import os
import logging
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand
)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

# ========== НАСТРОЙКИ (менять только здесь) ==========
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")          # токен от BotFather
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))      # твой цифровой ID
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")      # адрес от Render
PORT = int(os.environ.get("PORT", 10000))
# ====================================================

TICKETS_FILE = Path("tickets.json")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = Router()

# ---------- Заявки (просто JSON) ----------

def load_tickets() -> list:
    if not TICKETS_FILE.exists():
        return []
    try:
        return json.loads(TICKETS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []

def save_tickets(tickets: list):
    TICKETS_FILE.write_text(
        json.dumps(tickets, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

def add_ticket(user_id: int, username: str, text: str) -> int:
    tickets = load_tickets()
    ticket_id = len(tickets) + 1
    tickets.append({
        "id": ticket_id,
        "user_id": user_id,
        "username": username or "unknown",
        "text": text,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": "new"
    })
    save_tickets(tickets)
    return ticket_id

# ---------- Кнопки ----------

def faq_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Микрофон / HTTPS", callback_data="faq:mic")],
        [InlineKeyboardButton(text="Экспорт", callback_data="faq:export")],
        [InlineKeyboardButton(text="Сохранение проекта", callback_data="faq:save")],
        [InlineKeyboardButton(text="Ошибки 42 / 52 / 67", callback_data="faq:errors")],
        [InlineKeyboardButton(text="Микшер", callback_data="faq:mixer")],
        [InlineKeyboardButton(text="Loop / тональность", callback_data="faq:loop")],
        [InlineKeyboardButton(text="Порядок дорожек", callback_data="faq:tracks")],
        [InlineKeyboardButton(text="Назад", callback_data="menu:main")],
    ])

def main_menu_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="FAQ", callback_data="menu:faq")],
        [InlineKeyboardButton(text="Сообщить о баге", callback_data="menu:bug")],
        [InlineKeyboardButton(text="Ссылки", callback_data="menu:links")],
        [InlineKeyboardButton(text="О проекте", callback_data="menu:about")],
    ])

# ---------- Тексты FAQ ----------

FAQ = {
    "mic": (
        "Микрофон не работает\n\n"
        "Микрофон в браузере доступен только по HTTPS.\n"
        "Открой ShizaLoops по адресу https://fr1ry.github.io/ShizaLoops/\n"
        "Если открываешь через file:// или http:// — микрофон не запустится.\n"
        "Также проверь, что браузер запросил разрешение на микрофон."
    ),
    "export": (
        "Экспорт\n\n"
        "Экспорт доступен в меню приложения.\n"
        "M4A — быстрый вариант, офлайн-экспорт — дольше, но работает без сети.\n"
        "Если экспорт завис — попробуй уменьшить длину трека или закрыть лишние вкладки."
    ),
    "save": (
        "Сохранение проекта\n\n"
        "Проект сохраняется в localStorage браузера.\n"
        "Это значит: он останется на этом устройстве и в этом браузере.\n"
        "Очистка данных браузера удалит проекты. Для переноса используй экспорт."
    ),
    "errors": (
        "Ошибки 42 / 52 / 67\n\n"
        "42 — обычно связано с аудио-контекстом. Перезагрузи страницу и снова нажми Play.\n"
        "52 — не хватает памяти или сэмпл не загрузился. Уменьши количество дорожек.\n"
        "67 — конфликт при сохранении/загрузке. Проверь, не открыт ли проект в другой вкладке.\n"
        "Если ошибка повторяется — напиши через «Сообщить о баге» с описанием шагов."
    ),
    "mixer": (
        "Микшер\n\n"
        "Микшер открывается кнопкой в верхней панели (иконка ползунков).\n"
        "Если не видишь — поверни телефон горизонтально или обнови страницу.\n"
        "В микшере можно менять громкость и панораму каждой дорожки."
    ),
    "loop": (
        "Loop и тональность\n\n"
        "Loop включается на таймлайне: выдели область и нажми кнопку повтора.\n"
        "Тональность меняется в настройках проекта (иконка шестерёнки).\n"
        "Если Loop не срабатывает — проверь, что выделение не пустое."
    ),
    "tracks": (
        "Порядок дорожек\n\n"
        "Порядок дорожек меняется перетаскиванием за левую часть заголовка дорожки.\n"
        "На телефоне — удерживай палец на заголовке и тяни вверх/вниз.\n"
        "Если не получается — попробуй в горизонтальной ориентации."
    ),
}

# ---------- Состояние пользователя (кто сейчас пишет баг) ----------

USER_STATE = {}

async def state_set(user_id: int, state: str):
    USER_STATE[user_id] = state

def state_get(user_id: int) -> str:
    return USER_STATE.get(user_id, "")

def state_clear(user_id: int):
    USER_STATE.pop(user_id, None)

# ---------- Команды ----------

@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "Бот поддержки ShizaLoops\n\n"
        "Выбери раздел:",
        reply_markup=main_menu_keyboard()
    )

@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "Команды:\n"
        "/start — главное меню\n"
        "/faq — частые вопросы\n"
        "/bugs — сообщить о баге\n"
        "/links — ссылки\n"
        "/about — о проекте\n"
        "/version — версия бота",
        reply_markup=main_menu_keyboard()
    )

@router.message(Command("faq"))
async def cmd_faq(message: Message):
    await message.answer("Выбери тему:", reply_markup=faq_keyboard())

@router.message(Command("bugs"))
async def cmd_bugs(message: Message):
    await message.answer(
        "Опиши баг одним сообщением.\n"
        "Укажи: устройство, браузер, что делал, что пошло не так.\n"
        "Я передам разработчику."
    )
    await state_set(message.from_user.id, "awaiting_bug")

@router.message(Command("links"))
async def cmd_links(message: Message):
    await message.answer(
        "Ссылки:\n\n"
        "Сайт: https://fr1ry.github.io/ShizaLoops/\n"
        "GitHub: https://github.com/fr1ry/ShizaLoops\n"
        "ТГК: https://t.me/ShizaLoopsProject\n"
        "TikTok: https://www.tiktok.com/@shizaloops",
        disable_web_page_preview=True
    )

@router.message(Command("about"))
async def cmd_about(message: Message):
    await message.answer(
        "ShizaLoops — мобильная веб-DAW.\n"
        "Таймлайн, пиано-ролл, драм-машина, микшер, эффекты, VoxNote.\n"
        "Работает в браузере, проект хранится в localStorage.\n"
        "Разработчик: Fr1ry"
    )

@router.message(Command("version"))
async def cmd_version(message: Message):
    await message.answer("Bot v1.0 · ShizaLoops support")

# ---------- Обработка кнопок ----------

@router.callback_query(F.data == "menu:main")
async def cb_main(call: CallbackQuery):
    await call.message.edit_text("Выбери раздел:", reply_markup=main_menu_keyboard())
    await call.answer()

@router.callback_query(F.data == "menu:faq")
async def cb_faq(call: CallbackQuery):
    await call.message.edit_text("Выбери тему:", reply_markup=faq_keyboard())
    await call.answer()

@router.callback_query(F.data == "menu:bug")
async def cb_bug(call: CallbackQuery):
    await call.message.edit_text(
        "Опиши баг одним сообщением.\n"
        "Укажи устройство, браузер, что делал."
    )
    await state_set(call.from_user.id, "awaiting_bug")
    await call.answer()

@router.callback_query(F.data == "menu:links")
async def cb_links(call: CallbackQuery):
    await call.message.edit_text(
        "Сайт: https://fr1ry.github.io/ShizaLoops/\n"
        "GitHub: https://github.com/fr1ry/ShizaLoops\n"
        "ТГК: https://t.me/ShizaLoopsProject\n"
        "TikTok: https://www.tiktok.com/@shizaloops",
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:main")]
        ])
    )
    await call.answer()

@router.callback_query(F.data == "menu:about")
async def cb_about(call: CallbackQuery):
    await call.message.edit_text(
        "ShizaLoops — мобильная веб-DAW.\n"
        "Разработчик: Fr1ry\n"
        "Бот v1.0",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:main")]
        ])
    )
    await call.answer()

@router.callback_query(F.data.startswith("faq:"))
async def cb_faq_answer(call: CallbackQuery):
    key = call.data.split(":")[1]
    text = FAQ.get(key, "Нет ответа.")
    await call.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Назад к FAQ", callback_data="menu:faq")],
            [InlineKeyboardButton(text="Главное меню", callback_data="menu:main")],
        ])
    )
    await call.answer()

# ---------- Приём текста (заявки) ----------

@router.message(F.text)
async def handle_text(message: Message):
    uid = message.from_user.id

    # Админская команда /list
    if uid == ADMIN_ID and message.text == "/list":
        tickets = load_tickets()
        if not tickets:
            await message.answer("Заявок нет.")
            return
        lines = [
            f"#{t['id']} [{t['status']}] {t['username']}: {t['text'][:100]}"
            for t in tickets[-15:]
        ]
        await message.answer("Заявки:\n\n" + "\n\n".join(lines))
        return

    # Обычный пользователь в режиме "пишет баг"
    if state_get(uid) == "awaiting_bug":
        tid = add_ticket(uid, message.from_user.username or "", message.text)
        state_clear(uid)
        await message.answer(
            f"Спасибо, заявка #{tid} принята.\n"
            "Разработчик получит её и ответит, если нужно."
        )
        # Пересылка тебе в личку
        if ADMIN_ID:
            try:
                await message.bot.send_message(
                    ADMIN_ID,
                    f"Новая заявка #{tid}\n"
                    f"От: @{message.from_user.username or 'no_username'} (id: {uid})\n"
                    f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
                    f"{message.text}"
                )
            except Exception as e:
                logger.error(f"Не удалось отправить админу: {e}")
        return

    # Всё остальное
    await message.answer(
        "Не понял. Используй /start или выбери действие:",
        reply_markup=main_menu_keyboard()
    )

# ---------- Запуск через webhook ----------

async def on_startup(bot: Bot):
    if WEBHOOK_URL:
        await bot.set_webhook(f"{WEBHOOK_URL}/webhook")
        logger.info(f"Webhook установлен: {WEBHOOK_URL}/webhook")
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="faq", description="Частые вопросы"),
        BotCommand(command="bugs", description="Сообщить о баге"),
        BotCommand(command="links", description="Ссылки"),
        BotCommand(command="about", description="О проекте"),
        BotCommand(command="version", description="Версия"),
    ])

async def main():
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    app = web.Application()
    SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path="/webhook")
    setup_application(app, dp, bot=bot)

    dp.startup.register(on_startup)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info(f"Бот запущен на порту {PORT}")

    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
