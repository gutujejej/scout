"""Forex trend bot: H1 EMA 20/50 cross, EMA 200 filter, ATR stops. Runs on MetaApi."""
import asyncio, logging, math, os
from datetime import datetime, timedelta, timezone
from metaapi_cloud_sdk import MetaApi

TOKEN = os.environ["METAAPI_TOKEN"]
ACCOUNT_ID = os.environ["METAAPI_ACCOUNT_ID"]
SYMBOLS = os.getenv("SYMBOLS", "EURUSD,GBPUSD,USDJPY").split(",")
RISK = float(os.getenv("RISK_PERCENT", "0.5")) / 100
MAX_DAILY_LOSS = float(os.getenv("MAX_DAILY_LOSS_PERCENT", "2")) / 100
MAX_POSITIONS = int(os.getenv("MAX_POSITIONS", "2"))
DRY_RUN = os.getenv("DRY_RUN", "true").lower() != "false"
ALLOW_LIVE = os.getenv("ALLOW_LIVE", "false").lower() == "true"
MAGIC = 20261215
log = logging.getLogger("bot")

def ema(values, n):
    out, k = [values[0]], 2 / (n + 1)
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out

def atr(c, n=14):
    tr = [max(b["high"] - b["low"], abs(b["high"] - a["close"]), abs(b["low"] - a["close"]))
          for a, b in zip(c, c[1:])]
    return sum(tr[-n:]) / n

def signal(candles):
    closes = [c["close"] for c in candles]
    fast, slow, trend = ema(closes, 20), ema(closes, 50), ema(closes, 200)
    if fast[-2] <= slow[-2] and fast[-1] > slow[-1] and closes[-1] > trend[-1]:
        return "buy"
    if fast[-2] >= slow[-2] and fast[-1] < slow[-1] and closes[-1] < trend[-1]:
        return "sell"
    return None

async def deals_since(conn, start):
    res = await conn.get_deals_by_time_range(start, datetime.now(timezone.utc) + timedelta(days=1))
    return [d for d in res["deals"] if d["type"] in ("DEAL_TYPE_BUY", "DEAL_TYPE_SELL")]

async def check(account, conn, symbol):
    now = datetime.now(timezone.utc)
    candles = await account.get_historical_candles(symbol, "1h", None, 500)
    candles = [c for c in candles if c["time"] + timedelta(hours=1) <= now]
    if len(candles) < 250:
        return
    closed_at = candles[-1]["time"] + timedelta(hours=1)
    if now - closed_at > timedelta(minutes=10):   # stale signal or market closed
        return
    side = signal(candles)
    if not side:
        return

    positions = await conn.get_positions()
    if len(positions) >= MAX_POSITIONS or any(p["symbol"] == symbol for p in positions):
        return
    if any(d.get("symbol") == symbol for d in await deals_since(conn, closed_at)):
        return

    info = await conn.get_account_information()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    closed_pnl = sum(d.get("profit", 0) + d.get("commission", 0) + d.get("swap", 0)
                     for d in await deals_since(conn, today))
    day_start = info["balance"] - closed_pnl
    if day_start - info["equity"] >= day_start * MAX_DAILY_LOSS:
        log.warning("Daily loss limit hit, no new trades")
        return

    await conn.subscribe_to_market_data(symbol)
    price = await conn.get_symbol_price(symbol)
    spec = await conn.get_symbol_specification(symbol)
    a = atr(candles)
    if price["ask"] - price["bid"] > 0.15 * a:
        log.info("%s spread too wide", symbol)
        return

    entry = price["ask"] if side == "buy" else price["bid"]
    direction = 1 if side == "buy" else -1
    sl = round(entry - direction * 2 * a, spec["digits"])
    tp = round(entry + direction * 3 * a, spec["digits"])
    loss_per_lot = abs(entry - sl) / spec["tickSize"] * price["lossTickValue"]
    step = spec["volumeStep"]
    lots = round(math.floor(info["equity"] * RISK / loss_per_lot / step) * step, 2)
    lots = min(lots, spec["maxVolume"])
    if lots < spec["minVolume"]:
        log.info("%s skipped: minimum lot would exceed risk limit", symbol)
        return

    log.info("%s %s %.2f lots sl=%s tp=%s dry_run=%s", side.upper(), symbol, lots, sl, tp, DRY_RUN)
    if not DRY_RUN:
        order = conn.create_market_buy_order if side == "buy" else conn.create_market_sell_order
        result = await order(symbol, lots, sl, tp, {"magic": MAGIC})
        log.info("Result: %s", result.get("stringCode"))

async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    api = MetaApi(TOKEN)
    account = await api.metatrader_account_api.get_account(ACCOUNT_ID)
    if account.state != "DEPLOYED":
        await account.deploy()
    await account.wait_connected()
    conn = account.get_rpc_connection()
    await conn.connect()
    await conn.wait_synchronized()

    info = await conn.get_account_information()
    if info.get("type") != "ACCOUNT_TRADE_MODE_DEMO" and not ALLOW_LIVE:
        raise RuntimeError("Not a demo account. Set ALLOW_LIVE=true only if you mean it.")
    log.info("Started. Equity %s %s, dry_run=%s", info["equity"], info["currency"], DRY_RUN)

    while True:
        for symbol in SYMBOLS:
            try:
                await check(account, conn, symbol.strip())
            except Exception:
                log.exception("Error on %s", symbol)
        await asyncio.sleep(60)

if __name__ == "__main__":
    asyncio.run(main())
