"""Fetch 1h candles from Deriv public WebSocket API (no auth token needed).

Usage: python fetch_candles.py SYMBOL [DAYS]
Writes data/<SYMBOL>_1h.csv
"""
import asyncio, json, sys, time, csv, os
import websockets

URL = "wss://ws.derivws.com/websockets/v3?app_id=1089"  # 1089 = Deriv public demo app id
GRAN = 3600
MAX_COUNT = 5000

async def fetch(symbol, days):
    start_target = int(time.time()) - days * 86400
    end = "latest"
    rows = {}
    async with websockets.connect(URL, max_size=2**24) as ws:
        # symbol availability check
        await ws.send(json.dumps({"active_symbols": "brief", "product_type": "basic"}))
        syms = json.loads(await ws.recv())
        info = next((s for s in syms.get("active_symbols", []) if s["symbol"] == symbol), None)
        print(f"{symbol}: active_symbols entry ->", None if info is None else
              {k: info.get(k) for k in ("display_name", "market", "pip", "exchange_is_open")})
        while True:
            req = {"ticks_history": symbol, "style": "candles", "granularity": GRAN,
                   "end": end, "count": MAX_COUNT, "adjust_start_time": 1}
            await ws.send(json.dumps(req))
            resp = json.loads(await ws.recv())
            if "error" in resp:
                print("ERROR:", resp["error"]); break
            candles = resp.get("candles", [])
            if not candles:
                break
            new = 0
            for c in candles:
                if c["epoch"] not in rows:
                    rows[c["epoch"]] = c; new += 1
            first = min(c["epoch"] for c in candles)
            print(f"  got {len(candles)} candles, first={time.strftime('%Y-%m-%d %H:%M', time.gmtime(first))}, new={new}")
            if first <= start_target or new == 0 or len(candles) < MAX_COUNT // 2:
                break
            end = first - 1
    out = [rows[k] for k in sorted(rows) if k >= start_target]
    path = os.path.join(os.path.dirname(__file__), "data", f"{symbol}_1h.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["epoch", "open", "high", "low", "close"])
        for c in out:
            w.writerow([c["epoch"], c["open"], c["high"], c["low"], c["close"]])
    if out:
        print(f"{symbol}: saved {len(out)} candles {time.strftime('%Y-%m-%d', time.gmtime(out[0]['epoch']))} -> "
              f"{time.strftime('%Y-%m-%d', time.gmtime(out[-1]['epoch']))} to {path}")

if __name__ == "__main__":
    asyncio.run(fetch(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 365))
