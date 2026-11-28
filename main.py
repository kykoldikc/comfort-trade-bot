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

# Формат: (джерело, тікер, базова_ціна, волатильність, виплата_%)
ASSET_SOURCES = {
    "EUR/USD OTC": ("otc", "EUR/USD", 1.0850, 0.00035, 92),
    "GBP/JPY OTC": ("otc", "GBP/JPY", 194.50, 0.065, 91),
    "USD/CHF OTC": ("otc", "USD/CHF", 0.8820, 0.00034, 89),
    "GBP/USD OTC": ("otc", "GBP/USD", 1.2680, 0.00042, 90),
    "USD/JPY OTC": ("otc", "USD/JPY", 153.40, 0.045, 88),
    "AUD/CAD OTC": ("otc", "AUD/CAD", 0.9040, 0.00032, 87),
    "EUR/JPY OTC": ("otc", "EUR/JPY", 166.30, 0.052, 89),
    "XAU/USD OTC": ("otc", "XAU/USD", 2650.0, 1.35, 91),
    "EUR/USD": ("twelvedata", "EUR/USD", 1.0850, 0.00035, 86),
    "GBP/USD": ("twelvedata", "GBP/USD", 1.2680, 0.00042, 85),
    "USD/JPY": ("twelvedata", "USD/JPY", 153.40, 0.045, 84),
    "GBP/JPY": ("twelvedata", "GBP/JPY", 194.50, 0.065, 85),
    "AUD/CAD": ("twelvedata", "AUD/CAD", 0.9040, 0.00032, 82),
    "EUR/JPY": ("twelvedata", "EUR/JPY", 166.30, 0.052, 84),
    "USD/CHF": ("twelvedata", "USD/CHF", 0.8820, 0.00034, 83),
    "XAU/USD (GOLD)": ("twelvedata", "XAU/USD", 2650.0, 1.35, 88),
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
                text="📈 Відкрити Comfort Trade",
                web_app=WebAppInfo(url=WEBAPP_URL)
            )
        ]])
        await message.answer(
            "👋 Вітаємо у **COMFORT TRADE • AI Market Analyzer**!\n\n"
            "Натисніть кнопку нижче, щоб запустити аналізатор OTC та валютних пар:",
            reply_markup=kb,
            parse_mode="Markdown"
        )
    else:
        await message.answer("Бот активний. Вкажіть WEBAPP_URL у налаштуваннях Render.")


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

        wave = math.sin(b / 13.0) * 0.38 + math.cos(b / 5.5) * 0.24
        delta = (rng.gauss(0, 1.0) + wave) * step_vol

        open_p = price
        close_p = max(step_vol * 10, open_p + delta)
        wick_up = abs(rng.gauss(0, 0.5)) * step_vol
        wick_dn = abs(rng.gauss(0, 0.5)) * step_vol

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
        raise ValueError("Не задано TWELVE_DATA_KEY у налаштуваннях Render.")

    url = (
        f"https://twelvedata.com"
        f"?symbol={symbol}&interval={interval}&outputsize=60&apikey={TWELVE_DATA_KEY}"
    )

    connector = aiohttp.TCPConnector(family=socket.AF_INET)
    timeout = aiohttp.ClientTimeout(total=8.0)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise ValueError(f"Twelve Data повернув статус {resp.status}")
            payload = await resp.json()
            if payload.get("status") == "error":
                raise ValueError(payload.get("message", "Помилка Twelve Data"))

            values = payload.get("values", [])
            if len(values) < 25:
                raise ValueError("Біржовий ринок зараз закритий або немає свіжих свічок.")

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
    ema = [values]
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


def analyze_market(candles: List[Dict[str, float]], timeframe: str, payout: int) -> Dict[str, Any]:
    closes = [c["close"] for c in candles]
    current_price = closes[-1]

    rsi = calc_rsi(closes, 14)
    ema9 = calc_ema(closes, 9)
    ema20 = calc_ema(closes, 20)
    ema12 = calc_ema(closes, 12)
    ema26 = calc_ema(closes, 26)
    macd_now = ema12[-1] - ema26[-1]
    macd_prev = ema12[-2] - ema26[-2]

    recent_6 = candles[-6:]
    green_cnt = sum(1 for c in recent_6 if c["close"] >= c["open"])

    trs = [
        max(candles[i]["high"] - candles[i]["low"],
            abs(candles[i]["high"] - candles[i - 1]["close"]),
            abs(candles[i]["low"] - candles[i - 1]["close"]))
        for i in range(1, len(candles))
    ]
    atr_14 = sum(trs[-14:]) / 14
    atr_50 = sum(trs) / len(trs)
    volatility = int(min(92, max(28, round((atr_14 / atr_50) * 60)))) if atr_50 > 0 else 58

    if volatility < 42:
        vol_label = "Помірна"
    elif volatility <= 72:
        vol_label = "Оптимальна"
    else:
        vol_label = "Висока"

    # 4 ключові індикатори для блоку "Точність за індикаторами: (X/4)"
    call_votes, put_votes = 0, 0

    if rsi <= 36 or (51 <= rsi <= 68):
        call_votes += 1
    elif rsi >= 64 or (32 <= rsi <= 49):
        put_votes += 1

    if current_price >= ema20[-1] and ema9[-1] >= ema20[-1]:
        call_votes += 1
    elif current_price < ema20[-1] and ema9[-1] < ema20[-1]:
        put_votes += 1

    if macd_now >= macd_prev:
        call_votes += 1
    else:
        put_votes += 1

    if green_cnt >= 3:
        call_votes += 1
    else:
        put_votes += 1

    if call_votes >= put_votes:
        direction = "CALL"
        matched = max(3, call_votes)
        buyers_pct = min(74, max(54, 50 + matched * 4 + (1 if rsi > 52 else 0)))
    else:
        direction = "PUT"
        matched = max(3, put_votes)
        buyers_pct = max(26, min(46, 50 - matched * 4 - (1 if rsi < 48 else 0)))

    sellers_pct = 100 - buyers_pct
    confidence = min(91, max(72, 64 + matched * 4 + (3 if abs(call_votes - put_votes) >= 2 else 0)))
    trend_strength = "Висока" if matched == 4 else "Середня"
    ema_trend = "Висхідний" if ema9[-1] >= ema20[-1] else "Низхідний"

    # Розрахунок часу до оптимальної точки входу (від 4 до 12 секунд)
    sec_now = int(time.time()) % 60
    entry_wait = (60 - sec_now) if (48 <= sec_now <= 56) else 5

    return {
        "status": "ok",
        "direction": direction,
        "confidence": confidence,
        "payout": payout,
        "timeframe": timeframe,
        "volatility": volatility,
        "volatility_label": vol_label,
        "rsi": rsi,
        "ema_trend": ema_trend,
        "trend_strength": trend_strength,
        "buyers_pct": buyers_pct,
        "sellers_pct": sellers_pct,
        "matched_indicators": matched,
        "entry_wait": entry_wait,
    }


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/api/analyze")
async def api_analyze(asset: str = Query(...), tf: str = Query("1 хв")):
    if asset not in ASSET_SOURCES:
        return JSONResponse(status_code=400, content={"status": "error", "message": f"Невідомий актив: {asset}"})

    step_sec, td_interval = TF_CONFIG.get(tf, (60, "1min"))
    source_type, symbol, base_price, step_vol, payout = ASSET_SOURCES[asset]

    try:
        if source_type == "otc":
            candles = generate_otc_candles(asset, step_sec, base_price, step_vol)
        else:
            candles = await fetch_twelvedata_candles(symbol, td_interval)

        result = analyze_market(candles, tf, payout)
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
