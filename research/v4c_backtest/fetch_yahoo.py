"""Fetch gold candles from Yahoo Finance chart API -> data/<name>.csv (epoch,open,high,low,close).
Usage: python fetch_yahoo.py SYMBOL INTERVAL (period1 period2 | range) OUTNAME
"""
import json, sys, urllib.request, csv, os, time
sym, interval = sys.argv[1], sys.argv[2]
if len(sys.argv) == 6:
    q = f"period1={sys.argv[3]}&period2={sys.argv[4]}"; out = sys.argv[5]
else:
    q = f"range={sys.argv[3]}"; out = sys.argv[4]
url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?interval={interval}&{q}"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
d = json.load(urllib.request.urlopen(req, timeout=60))
r = d["chart"]["result"][0]; ts = r["timestamp"]; qd = r["indicators"]["quote"][0]
rows = [(t, o, h, l, c) for t, o, h, l, c in zip(ts, qd["open"], qd["high"], qd["low"], qd["close"])
        if None not in (o, h, l, c)]
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", out)
with open(p, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["epoch", "open", "high", "low", "close"]); w.writerows(rows)
g = lambda t: time.strftime("%Y-%m-%d %H:%M", time.gmtime(t))
print(f"{sym} {interval}: {len(rows)} bars {g(rows[0][0])} -> {g(rows[-1][0])} first close {rows[0][4]:.1f} last {rows[-1][4]:.1f} -> {p}")
