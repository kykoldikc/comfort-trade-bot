import os
import time
import math
import random
import socket
import hashlib
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import List, Dict, Any

import aiohttp
from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY", "").strip()

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

ASSET_SOURCES = {
    "EUR/USD OTC": ("otc", "EUR/USD", 1.0850, 0.00035),
    "GBP/USD OTC": ("otc", "GBP/USD", 1.2680, 0.00042),
    "USD/JPY OTC": ("otc", "USD/JPY", 153.40, 0.045),
    "GBP/JPY OTC": ("otc", "GBP/JPY", 194.50, 0.065),
    "AUD/CAD OTC": ("otc", "AUD/CAD", 0.9040, 0.00032),
    "EUR/JPY OTC": ("otc", "EUR/JPY", 166.30, 0.052),
    "USD/CHF OTC": ("otc", "USD/CHF", 0.8820, 0.00034),
    "XAU/USD OTC": ("otc", "XAU/USD", 2650.0, 1.35),
    "EUR/USD": ("twelvedata", "EUR/USD", 1.0850, 0.00035),
    "GBP/USD": ("twelvedata", "GBP/USD", 1.2680, 0.00042),
    "USD/JPY": ("twelvedata", "USD/JPY", 153.40, 0.045),
    "GBP/JPY": ("twelvedata", "GBP/JPY", 194.50, 0.065),
    "AUD/CAD": ("twelvedata", "AUD/CAD", 0.9040, 0.00032),
    "EUR/JPY": ("twelvedata", "EUR/JPY", 166.30, 0.052),
    "USD/CHF": ("twelvedata", "USD/CHF", 0.8820, 0.00034),
    "XAU/USD (GOLD)": ("twelvedata", "XAU/USD", 2650.0, 1.35),
}

TF_CONFIG = {
    "1 хв": (60, "1min"),
    "2 хв": (60, "1min"),
    "3 хв": (300, "5min"),
    "5 хв": (300, "5min"),
    "15 хв": (900, "15min"),
}
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    if WEBAPP_URL:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="📊 Відкрити Comfort Trade Pro",
                web_app=WebAppInfo(url=WEBAPP_URL)
            )
        ]])
        await message.answer(
            "👋 Вітаємо у **Comfort Trade Pro**!\n\n"
            "Натисніть кнопку нижче, щоб відкрити термінал аналізу OTC та валютних пар:",
            reply_markup=kb,
            parse_mode="Markdown"
        )
    else:
        await message.answer("Бот активний. Додайте WEBAPP_URL у налаштуваннях Render.")


async def polling_worker():
    if not bot:
        return
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    except Exception as e:
        logger.error(f"Помилка Telegram polling: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(polling_worker()) if bot else None
    yield
    if task:
        task.cancel()
    if bot:
        await bot.session.close()


app = FastAPI(lifespan=lifespan)


def generate_otc_candles(asset: str, step_sec: int, base_price: float, step_vol: float) -> List[Dict[str, float]]:
    current_bucket = int(time.time() // step_sec)
    start_bucket = current_bucket - 65
    candles = []
    price = base_price

    for b in range(start_bucket, current_bucket + 1):
        seed_str = f"{asset}:{step_sec}:{b}"
        seed_int = int(hashlib.sha256(seed_str.encode()).hexdigest()[:16], 16)
        rng = random.Random(seed_int)

        wave = math.sin(b / 14.0) * 0.35 + math.cos(b / 6.0) * 0.25
        delta = (rng.gauss(0, 1.0) + wave) * step_vol

        open_p = price
        close_p = max(step_vol * 10, open_p + delta)
        wick_up = abs(rng.gauss(0, 0.55)) * step_vol
        wick_dn = abs(rng.gauss(0, 0.55)) * step_vol

        candles.append({
            "open": round(open_p, 5),
            "high": round(max(open_p, close_p) + wick_up, 5),
            "low": round(min(open_p, close_p) - wick_dn, 5),
            "close": round(close_p, 5),
        })
        price = close_p

    return candles[-60:]
async def fetch_twelvedata_candles(symbol: str, interval: str) -> List[Dict[str, float]]:
    if not TWELVE_DATA_KEY:
        raise ValueError("Не задано TWELVE_DATA_KEY у налаштуваннях Environment на Render.")

    url = (
        f"https://twelvedata.com"
        f"?symbol={symbol}&interval={interval}&outputsize=60&apikey={TWELVE_DATA_KEY}"
    )

    connector = aiohttp.TCPConnector(family=socket.AF_INET)
    timeout = aiohttp.ClientTimeout(total=8.0)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise ValueError(f"Twelve Data повернув HTTP {resp.status}")
            payload = await resp.json()
            if payload.get("status") == "error":
                raise ValueError(payload.get("message", "Помилка Twelve Data API"))

            values = payload.get("values", [])
            if len(values) < 25:
                raise ValueError("Недостатньо свічок від Twelve Data для аналізу.")

            candles = []
            for row in reversed(values):
                candles.append({
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                })
            return candles


def calc_ema(values: List[float], period: int) -> List[float]:
    k = 2 / (period + 1)
    ema = [values[0]]
    for price in values[1:]:
        ema.append(price * k + ema[-1] * (1 - k))
    return ema


def calc_rsi(closes: List[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    gains, losses = [], []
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
    recent = candles[-period:]
    low_min = min(c["low"] for c in recent)
    high_max = max(c["high"] for c in recent)
    if high_max == low_min:
        return 50.0
    return round(((recent[-1]["close"] - low_min) / (high_max - low_min)) * 100.0, 1)


def calc_bollinger_pos(closes: List[float], period: int = 20) -> float:
    recent = closes[-period:]
    sma = sum(recent) / period
    std = (sum((x - sma) ** 2 for x in recent) / period) ** 0.5
    if std == 0:
        return 50.0
    upper, lower = sma + 2 * std, sma - 2 * std
    pos = ((closes[-1] - lower) / (upper - lower)) * 100.0
    return round(max(0.0, min(100.0, pos)), 1)
def analyze_market(candles: List[Dict[str, float]], timeframe: str, source_label: str) -> Dict[str, Any]:
    closes = [c["close"] for c in candles]
    current_price = closes[-1]

    rsi = calc_rsi(closes, 14)
    ema9 = calc_ema(closes, 9)
    ema21 = calc_ema(closes, 21)
    stoch = calc_stochastic(candles, 14)
    bb_pos = calc_bollinger_pos(closes, 20)

    ema12 = calc_ema(closes, 12)
    ema26 = calc_ema(closes, 26)
    macd_now = ema12[-1] - ema26[-1]
    macd_prev = ema12[-2] - ema26[-2]
    macd_up = macd_now > macd_prev

    recent_4 = candles[-4:]
    green_cnt = sum(1 for c in recent_4 if c["close"] > c["open"])
    red_cnt = sum(1 for c in recent_4 if c["close"] < c["open"])

    trs = [
        max(candles[i]["high"] - candles[i]["low"],
            abs(candles[i]["high"] - candles[i - 1]["close"]),
            abs(candles[i]["low"] - candles[i - 1]["close"]))
        for i in range(1, len(candles))
    ]
    atr_14 = sum(trs[-14:]) / 14
    atr_50 = sum(trs) / len(trs)
    volatility = int(min(95, max(18, round((atr_14 / atr_50) * 58)))) if atr_50 > 0 else 50

    call_votes, put_votes = 0, 0

    if rsi <= 34 or (52 <= rsi <= 68):
        call_votes += 1
    elif rsi >= 66 or (32 <= rsi <= 48):
        put_votes += 1

    if ema9[-1] > ema21[-1] and current_price >= ema9[-1]:
        call_votes += 1
    elif ema9[-1] < ema21[-1] and current_price <= ema9[-1]:
        put_votes += 1

    if stoch <= 25 or (52 <= stoch <= 78):
        call_votes += 1
    elif stoch >= 75 or (22 <= stoch <= 48):
        put_votes += 1

    if macd_up and macd_now >= 0:
        call_votes += 1
    elif not macd_up and macd_now <= 0:
        put_votes += 1

    if bb_pos <= 22 or (55 <= bb_pos <= 82 and green_cnt >= 2):
        call_votes += 1
    elif bb_pos >= 78 or (18 <= bb_pos <= 45 and red_cnt >= 2):
        put_votes += 1

    if call_votes >= put_votes:
        direction, signal_text, score = "CALL", "ВГОРУ (CALL)", call_votes
    else:
        direction, signal_text, score = "PUT", "ВНИЗ (PUT)", put_votes

    confidence = min(94, max(68, 66 + score * 5 + (3 if abs(call_votes - put_votes) >= 2 else 0)))
    decimals = 2 if current_price > 50 else 5

    return {
        "status": "ok",
        "direction": direction,
        "signal": signal_text,
        "confidence": confidence,
        "price": round(current_price, decimals),
        "timeframe": timeframe,
        "source": source_label,
        "volatility": volatility,
        "indicators": {
            "rsi": rsi,
            "stochastic": stoch,
            "ema_trend": "Висхідний (EMA9 > EMA21)" if ema9[-1] > ema21[-1] else "Низхідний (EMA9 < EMA21)",
            "macd": "Бичачий імпульс" if macd_up else "Ведмежий імпульс",
            "bollinger": f"{bb_pos}% каналу",
        }
    }


@app.get("/api/analyze")
async def api_analyze(asset: str = Query(...), tf: str = Query("1 хв")):
    if asset not in ASSET_SOURCES:
        return JSONResponse(status_code=400, content={"status": "error", "message": f"Невідомий актив: {asset}"})

    step_sec, td_interval = TF_CONFIG.get(tf, (60, "1min"))
    source_type, symbol, base_price, step_vol = ASSET_SOURCES[asset]

    try:
        if source_type == "otc":
            candles = generate_otc_candles(asset, step_sec, base_price, step_vol)
            result = analyze_market(candles, tf, "Comfort Trade OTC 24/7")
        else:
            candles = await fetch_twelvedata_candles(symbol, td_interval)
            result = analyze_market(candles, tf, "Twelve Data Forex")

        result["asset"] = asset
        return result
    except Exception as e:
        logger.warning(f"Потік даних недоступний для {asset}: {e}")
        return JSONResponse(status_code=503, content={"status": "error", "message": str(e)})


if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def index():
    return FileResponse("static/index.html")
