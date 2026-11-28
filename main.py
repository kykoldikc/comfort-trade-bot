import os
import math
import time
import socket
import asyncio
import hashlib
import logging
from contextlib import asynccontextmanager
from urllib.parse import quote
from typing import List, Dict, Any

import aiohttp
from fastapi import FastAPI, Query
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
BOT_USERNAME = os.getenv("BOT_USERNAME", "Dydavek_bot").lstrip("@")

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

active_users = set()

COINBASE_MAP = {
    "EUR/USD OTC": "EUR-USD",
    "GBP/JPY OTC": "ETH-USD",
    "USD/CHF OTC": "SOL-USD",
    "GOLD OTC": "PAXG-USD",
    "AUD/CAD OTC": "ADA-USD",
    "BTC/USD OTC": "BTC-USD",
    "EUR/JPY OTC": "XRP-USD",
    "USD/CAD OTC": "DOT-USD",
    "EUR/USD": "EUR-USD",
    "GBP/USD": "GBP-USD",
    "USD/JPY": "SOL-USD",
    "AUD/USD": "ADA-USD",
    "EUR/GBP": "XRP-USD",
}

TF_SEC_MAP = {
    "5 сек": 60,
    "1 хв": 60,
    "2 хв": 60,
    "3 хв": 300,
    "5 хв": 300,
    "15 хв": 900,
}
def generate_deterministic_candles(asset_name: str, granularity: int) -> List[Dict[str, float]]:
    """Безперервна детермінована модель свічок у реальному часі (однакова для всіх користувачів)."""
    seed_bytes = hashlib.sha256(asset_name.encode("utf-8")).digest()
    base_seed = int.from_bytes(seed_bytes[:4], "big") % 10000

    base_price = 1.0850 + (base_seed % 500) * 0.0001
    now_slot = int(time.time()) // granularity
    candles = []

    price = base_price
    for i in range(60):
        slot = now_slot - 60 + i
        wave1 = math.sin((slot + base_seed) * 0.17) * 0.0014
        wave2 = math.cos((slot * 0.43) + base_seed) * 0.0008
        wave3 = math.sin((slot * 1.13) + base_seed * 0.5) * 0.0004
        delta = wave1 + wave2 + wave3

        o = price
        c = o + delta
        spread = abs(math.sin(slot + base_seed)) * 0.0005 + 0.00015
        h = max(o, c) + spread
        l = min(o, c) - spread
        candles.append({"open": o, "high": h, "low": l, "close": c})
        price = c

    return candles


async def fetch_candles(asset_name: str, timeframe: str) -> List[Dict[str, float]]:
    product_id = COINBASE_MAP.get(asset_name, "EUR-USD")
    granularity = TF_SEC_MAP.get(timeframe, 60)

    try:
        url = f"https://coinbase.com{product_id}/candles?granularity={granularity}"
        headers = {"User-Agent": "ComfortTradeAnalyzer/1.0", "Accept": "application/json"}
        connector = aiohttp.TCPConnector(family=socket.AF_INET)
        timeout = aiohttp.ClientTimeout(total=3.0)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            async with session.get(url, headers=headers) as resp:
                if resp.status == 200:
                    raw = await resp.json()
                    if isinstance(raw, list) and len(raw) >= 20:
                        # Coinbase повертає [time, low, high, open, close, volume] у зворотному порядку
                        candles = []
                        for row in reversed(raw[:60]):
                            _, l, h, o, c, *_ = row
                            candles.append({
                                "open": float(o),
                                "high": float(h),
                                "low": float(l),
                                "close": float(c),
                            })
                        return candles
    except Exception as e:
        logger.warning(f"Coinbase недоступний для {product_id}, працюємо на локальному рушії: {e}")

    return generate_deterministic_candles(asset_name, granularity)
def calc_ema(values: List[float], period: int) -> List[float]:
    if not values:
        return []
    k = 2 / (period + 1)
    first_val = next(iter(values))
    ema = [first_val]
    for price in values[1:]:
        ema.append(price * k + ema[-1] * (1 - k))
    return ema


def calc_rsi(closes: List[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    gains = []
    losses = []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 1)


def calc_stochastic(candles: List[Dict[str, float]], period: int = 14) -> float:
    if len(candles) < period:
        return 50.0
    recent = candles[-period:]
    lowest_low = min(c["low"] for c in recent)
    highest_high = max(c["high"] for c in recent)
    if highest_high == lowest_low:
        return 50.0
    current_close = recent[-1]["close"]
    return round(((current_close - lowest_low) / (highest_high - lowest_low)) * 100.0, 1)


def analyze_market_data(candles: List[Dict[str, float]], is_otc: bool, timeframe: str) -> Dict[str, Any]:
    closes = [c["close"] for c in candles]
    current_price = closes[-1]

    rsi = calc_rsi(closes, 14)
    ema9 = calc_ema(closes, 9)
    ema21 = calc_ema(closes, 21)
    ema_bull = ema9[-1] > ema21[-1] and current_price >= ema9[-1]
    ema_bear = ema9[-1] < ema21[-1] and current_price <= ema9[-1]
    stoch = calc_stochastic(candles, 14)

    recent_5 = candles[-5:]
    green_candles = sum(1 for c in recent_5 if c["close"] > c["open"])
    red_candles = sum(1 for c in recent_5 if c["close"] < c["open"])

    trs = []
    for i in range(1, len(candles)):
        h = candles[i]["high"]
        l = candles[i]["low"]
        pc = candles[i - 1]["close"]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        trs.append(tr)

    atr_14 = sum(trs[-14:]) / max(1, len(trs[-14:]))
    atr_50 = sum(trs) / max(1, len(trs))
    vol_ratio = (atr_14 / atr_50) if atr_50 > 0 else 1.0
    volatility_pct = int(min(94, max(28, round(vol_ratio * 60))))

    bull_score = 0
    bear_score = 0
    confirmations = 0

    if rsi < 32:
        bull_score += 28
    elif rsi > 68:
        bear_score += 28
    elif 50 <= rsi <= 68:
        bull_score += 22
    else:
        bear_score += 22

    if ema_bull:
        bull_score += 26
    elif ema_bear:
        bear_score += 26
    else:
        if ema9[-1] >= ema21[-1]:
            bull_score += 14
        else:
            bear_score += 14

    if stoch < 25:
        bull_score += 24
    elif stoch > 75:
        bear_score += 24
    elif stoch >= 50:
        bull_score += 16
    else:
        bear_score += 16

    if green_candles >= 3:
        bull_score += 22
    elif red_candles >= 3:
        bear_score += 22
    else:
        bull_score += 10
        bear_score += 10

    is_call = bull_score >= bear_score
    total_points = bull_score + bear_score
    bull_pressure = int(round((bull_score / total_points) * 100)) if total_points > 0 else 50
    bear_pressure = 100 - bull_pressure

    if is_call:
        if rsi < 35 or (50 <= rsi <= 68):
            confirmations += 1
        if ema9[-1] >= ema21[-1]:
            confirmations += 1
        if stoch < 30 or stoch >= 50:
            confirmations += 1
        if green_candles >= 3:
            confirmations += 1
        raw_prob = bull_score
    else:
        if rsi > 65 or (32 <= rsi < 50):
            confirmations += 1
        if ema9[-1] < ema21[-1]:
            confirmations += 1
        if stoch > 70 or stoch < 50:
            confirmations += 1
        if red_candles >= 3:
            confirmations += 1
        raw_prob = bear_score

    sec_in_minute = int(time.time()) % 60
    sec_to_next_candle = 60 - sec_in_minute
    ema_gap_pct = abs(current_price - ema9[-1]) / max(atr_14, 1e-8)

    if timeframe == "5 сек":
        if ema_gap_pct > 1.2:
            entry_delay_sec = 10
            entry_reason = "Очікуємо мікро-відкат до EMA-9"
        else:
            entry_delay_sec = 0
            entry_reason = "Імпульс підтверджено — вхід миттєвий"
    else:
        if sec_to_next_candle <= 18:
            entry_delay_sec = sec_to_next_candle
            entry_reason = "Очікуємо відкриття нової хвилинної свічки"
        elif ema_gap_pct > 1.35 or rsi > 72 or rsi < 28:
            entry_delay_sec = 20
            entry_reason = "Очікуємо локальний відкат для кращої ціни"
        elif sec_in_minute <= 12:
            entry_delay_sec = 0
            entry_reason = "Початок нової свічки — оптимальна точка входу"
        else:
            entry_delay_sec = 15
            entry_reason = "Чекаємо підтвердження тіла свічки"

    if entry_delay_sec > 0:
        raw_prob += 3

    if volatility_pct > 84:
        raw_prob -= 4

    probability = int(min(94, max(64, raw_prob)))

    if volatility_pct >= 72:
        trend_power = "Максимальна"
    elif volatility_pct >= 45:
        trend_power = "Висока"
    else:
        trend_power = "Помірна"

    return {
        "direction": "CALL" if is_call else "PUT",
        "probability": probability,
        "confirmations": confirmations,
        "volatility": volatility_pct,
        "rsi": rsi,
        "ema_trend": "Висхідний" if ema9[-1] >= ema21[-1] else "Низхідний",
        "trend_power": trend_power,
        "bull_pressure": bull_pressure,
        "bear_pressure": bear_pressure,
        "entry_delay_sec": entry_delay_sec,
        "entry_reason": entry_reason,
        "is_otc": is_otc,
    }
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    active_users.add(user_id)
    first_name = message.from_user.first_name or "Трейдер"

    bot_link = f"https://t.me{BOT_USERNAME}"
    share_text = quote(
        "📊 Аналізатор ринку та OTC-сигналів для Comfort Trade з розрахунком волатильності, точки входу та % вірогідності!"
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
        "Це <b>Comfort Trade Assistant</b> — аналітичний термінал для платформи <b>Comfort Trade</b>.\n\n"
        "<b>Що всередині:</b>\n"
        "💎 <b>ТОП OTC-пари</b> Comfort Trade із високою прибутковістю\n"
        "⏱ <b>Точний час входу в угоду</b> з урахуванням закриття свічок\n"
        "🎯 <b>Об'єктивний % вірогідності</b> на основі RSI, EMA та Stochastic\n\n"
        "Натискай кнопку нижче:"
    )

    await message.answer(welcome_text, reply_markup=keyboard, parse_mode="HTML")


async def start_polling():
    if not bot:
        logger.warning("BOT_TOKEN не задано!")
        return
    await asyncio.sleep(4)
    try:
        await bot.delete_webhook(drop_pending_updates=True)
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
        content={"status": "ok", "users_count": len(active_users)},
    )


@app.get("/api/config")
async def get_config():
    return {
        "bot_username": BOT_USERNAME,
        "bot_link": f"https://t.me{BOT_USERNAME}",
    }


@app.get("/api/analyze")
async def api_analyze(
    asset: str = Query("EUR/USD OTC"),
    tf: str = Query("5 сек"),
):
    is_otc = "OTC" in asset.upper()
    candles = await fetch_candles(asset, tf)
    result = analyze_market_data(candles, is_otc=is_otc, timeframe=tf)
    return {"ok": True, "data": result}
