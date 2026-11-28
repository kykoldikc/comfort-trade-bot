import os
import asyncio
import logging
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
BOT_USERNAME = os.getenv("BOT_USERNAME", "YourBot").lstrip("@")

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

active_users = set()


@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    active_users.add(user_id)
    first_name = message.from_user.first_name or "Трейдер"

    bot_link = f"https://t.me{BOT_USERNAME}"
    share_text = quote(
        "📊 Аналізатор ринку та OTC-сигналів для Comfort Trade з розрахунком волатильності та вірогідності!"
    )
    share_url = f"https://t.meshare/url?url={quote(bot_link)}&text={share_text}"

    buttons = []
    if WEBAPP_URL:
        buttons.append([
            InlineKeyboardButton(
                text="🚀 Відкрити аналізатор Comfort Trade",
                web_app=WebAppInfo(url=WEBAPP_URL),
            )
        ])
    buttons.append([
        InlineKeyboardButton(
            text="📤 Переслати другу",
            url=share_url,
        )
    ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    welcome_text = (
        f"Вітаю, <b>{first_name}</b>! 👋\n\n"
        "Це <b>Comfort Trade Assistant</b> — інтелектуальний помічник для аналізу ринку виключно під платформу <b>Comfort Trade</b>.\n\n"
        "<b>Що всередині:</b>\n"
        "💎 <b>ТОП OTC-пари</b> з найвищою прибутковістю прямо зараз\n"
        "📈 <b>Індикатор волатильності</b> та тиску покупців/продавців\n"
        "🎯 <b>Розрахунок % вірогідності</b> відпрацювання сигналу\n\n"
        "Натискай кнопку нижче, щоб запустити термінал:"
    )

    await message.answer(welcome_text, reply_markup=keyboard, parse_mode="HTML")


async def start_polling():
    if not bot:
        logger.warning("BOT_TOKEN не задано! Бот не запущений.")
        return
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Запуск Telegram бота у режимі polling...")
        await dp.start_polling(bot)
    except Exception as e:
        logger.error(f"Помилка polling: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    polling_task = asyncio.create_task(start_polling())
    yield
    polling_task.cancel()
    if bot:
        await bot.session.close()


app = FastAPI(title="Comfort Trade Mini App", lifespan=lifespan)

os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def serve_index():
    return FileResponse("static/index.html")


@app.get("/health")
async def health_check():
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "Comfort Trade Assistant",
            "users_count": len(active_users),
        },
    )


@app.get("/api/config")
async def get_config():
    return {
        "bot_username": BOT_USERNAME,
        "bot_link": f"https://t.me{BOT_USERNAME}",
    }
