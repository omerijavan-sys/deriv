"""V4-C rules backtest on 1h candles (research only; no live trading, no API token).

V4-C rules as specified:
  - Long only. Trend filter: close > EMA200.
  - Setup: RSI(14) drops below 35 ("armed"); entry when RSI then crosses above 40
    while close > EMA200. Signal on bar close, fill at NEXT bar open.
  - Stop loss: -2% from entry.
  - Trailing stop: activates once price reaches +3.5%, then trails 1% below the highest high.
  - Cooldown: no new entry for 4h after a losing exit.
Assumptions (not in the spec, stated explicitly):
  - RSI period 14 (Wilder), EMA200 on close, both on the 1h series.
  - Arm state clears after an entry; a new RSI<35 is needed for the next trade.
  - Intrabar: stops are checked against the bar low using the stop level known at
    bar open (a trail ratcheted by this bar's high is used from the next bar on).
    If the bar opens through the stop, fill at the open (gap). This is conservative.
  - Position is unlevered: notional = stake. PnL = stake * price return - costs.
  - Costs: round-trip cost as % of notional (spread + commission), split half on entry, half on exit.
"""
import argparse, csv, math, os, sys

def load(path):
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f):
            rows.append((int(r["epoch"]), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    return rows

def ema(vals, n):
    k = 2 / (n + 1); out = []; e = None
    for i, v in enumerate(vals):
        if i < n - 1: out.append(None); continue
        if e is None: e = sum(vals[:n]) / n
        else: e = v * k + e * (1 - k)
        out.append(e)
    return out

def rsi(vals, n=14):
    out = [None] * len(vals)
    if len(vals) <= n: return out
    gains = [max(vals[i] - vals[i-1], 0) for i in range(1, n + 1)]
    losses = [max(vals[i-1] - vals[i], 0) for i in range(1, n + 1)]
    ag, al = sum(gains) / n, sum(losses) / n
    out[n] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(vals)):
        d = vals[i] - vals[i-1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
        out[i] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    return out

def backtest(bars, start_balance=10.0, stake_frac=0.25, stake_cap=None, stake_min=0.0,
             cost_rt=0.0, sl=0.02, trail_start=0.035, trail=0.01, cooldown_s=4*3600,
             rsi_low=35, rsi_cross=40, ema_n=200, rsi_n=14, trade_from=0, lev=1.0):
    # lev>1 models a Deriv Multiplier: PnL = stake*lev*return, commission on notional,
    # loss capped at the stake (stop-out when price moves -1/lev against you).
    eff_sl = min(sl, 1.0 / lev) if lev > 1 else sl
    closes = [b[4] for b in bars]
    E, R = ema(closes, ema_n), rsi(closes, rsi_n)
    bal = start_balance; trades = []; equity = []
    armed = False; pos = None; cooldown_until = 0; skipped_min = 0
    first_idx = max(ema_n, rsi_n + 1)
    for i in range(first_idx, len(bars)):
        t, o, h, l, c = bars[i]
        # --- manage open position on this bar ---
        if pos is not None:
            stop = pos["stop"]
            if pos["trail_on"]:
                stop = max(stop, pos["peak"] * (1 - trail))
            exit_px = None
            if o <= stop: exit_px = o                      # gapped through stop
            elif l <= stop: exit_px = stop
            if exit_px is not None:
                gross = pos["stake"] * lev * (exit_px / pos["entry"] - 1)
                fee = pos["stake"] * lev * cost_rt
                pnl = max(gross, -pos["stake"]) - fee
                bal += pnl
                trades.append(dict(entry_t=pos["t"], exit_t=t, entry=pos["entry"], exit=exit_px,
                                   stake=pos["stake"], pnl=pnl, ret=pnl / pos["stake"],
                                   reason="trail" if pos["trail_on"] and exit_px >= pos["stop"] * 1.0000001 else "stop",
                                   bars=i - pos["i"]))
                if pnl < 0: cooldown_until = t + cooldown_s
                pos = None
            else:
                pos["peak"] = max(pos["peak"], h)
                if pos["peak"] >= pos["entry"] * (1 + trail_start): pos["trail_on"] = True
        # mark-to-market equity at close
        mtm = bal + (max(pos["stake"] * lev * (c / pos["entry"] - 1), -pos["stake"]) - pos["stake"] * lev * cost_rt / 2 if pos else 0)
        equity.append((t, mtm))
        # --- signal on close of bar i, fill next bar open ---
        if R[i] is not None and R[i] < rsi_low: armed = True
        if (pos is None and armed and i + 1 < len(bars) and R[i-1] is not None
                and R[i-1] <= rsi_cross < R[i] and c > E[i] and t >= trade_from):
            stake = bal * stake_frac
            if stake_cap is not None: stake = min(stake, stake_cap)
            if stake < stake_min or stake <= 0:
                skipped_min += 1; armed = False; continue
            nt, no = bars[i+1][0], bars[i+1][1]
            if nt < cooldown_until: continue
            pos = dict(t=nt, i=i+1, entry=no, stake=stake, stop=no * (1 - eff_sl), peak=no, trail_on=False)
            armed = False
    # close any open position at last close
    if pos is not None:
        t, c = bars[-1][0], bars[-1][4]
        pnl = max(pos["stake"] * lev * (c / pos["entry"] - 1), -pos["stake"]) - pos["stake"] * lev * cost_rt
        bal += pnl
        trades.append(dict(entry_t=pos["t"], exit_t=t, entry=pos["entry"], exit=c, stake=pos["stake"],
                           pnl=pnl, ret=pnl / pos["stake"], reason="end", bars=len(bars) - 1 - pos["i"]))
        equity[-1] = (t, bal)
    return dict(balance=bal, trades=trades, equity=equity, skipped_min=skipped_min, first_idx=first_idx)

def max_dd(equity):
    peak = -math.inf; dd = 0.0
    for _, v in equity:
        peak = max(peak, v); dd = max(dd, (peak - v) / peak if peak > 0 else 0)
    return dd

def summarize(name, bars, res, start_balance, cost_rt, trade_from=0):
    tr = res["trades"]; wins = [x for x in tr if x["pnl"] > 0]; losses = [x for x in tr if x["pnl"] <= 0]
    fi = max(res["first_idx"], next(i for i, b in enumerate(bars) if b[0] >= trade_from))
    res = dict(res, equity=[e for e in res["equity"] if e[0] >= bars[fi][0]] or res["equity"])
    bh_px0, bh_px1 = bars[fi][1], bars[-1][4]
    bh_ret = bh_px1 / bh_px0 - 1 - cost_rt
    bh_eq = [(b[0], start_balance * b[4] / bh_px0) for b in bars[fi:]]
    gross_w = sum(x["pnl"] for x in wins); gross_l = -sum(x["pnl"] for x in losses)
    return {
        "market": name,
        "period": f"{fmt(bars[0][0])} -> {fmt(bars[-1][0])} ({len(bars)} bars)",
        "final_balance": res["balance"],
        "return_pct": (res["balance"] / start_balance - 1) * 100,
        "trades": len(tr),
        "win_rate_pct": 100 * len(wins) / len(tr) if tr else 0,
        "avg_win": gross_w / len(wins) if wins else 0,
        "avg_loss": -gross_l / len(losses) if losses else 0,
        "avg_win_pct_of_stake": 100 * sum(x["ret"] for x in wins) / len(wins) if wins else 0,
        "avg_loss_pct_of_stake": 100 * sum(x["ret"] for x in losses) / len(losses) if losses else 0,
        "profit_factor": gross_w / gross_l if gross_l > 0 else float("inf"),
        "expectancy_pct_per_trade": 100 * sum(x["ret"] for x in tr) / len(tr) if tr else 0,
        "max_dd_pct": 100 * max_dd(res["equity"]),
        "worst_loss": min((x["pnl"] for x in tr), default=0),
        "worst_loss_pct_of_stake": 100 * min((x["ret"] for x in tr), default=0),
        "bh_return_pct": 100 * bh_ret,
        "bh_max_dd_pct": 100 * max_dd(bh_eq),
        "skipped_below_min_stake": res["skipped_min"],
    }

def fmt(t):
    import time; return time.strftime("%Y-%m-%d", time.gmtime(t))

def print_table(rows):
    keys = ["market", "cost_rt_pct", "final_balance", "return_pct", "trades", "win_rate_pct", "avg_win", "avg_loss",
            "avg_win_pct_of_stake", "avg_loss_pct_of_stake", "profit_factor", "expectancy_pct_per_trade",
            "max_dd_pct", "worst_loss", "worst_loss_pct_of_stake", "bh_return_pct", "bh_max_dd_pct"]
    print("| " + " | ".join(keys) + " |"); print("|" + "---|" * len(keys))
    for r in rows:
        cells = []
        for k in keys:
            v = r.get(k, "")
            cells.append(f"{v:.2f}" if isinstance(v, float) else str(v))
        print("| " + " | ".join(cells) + " |")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+", help="data/<SYMBOL>_1h.csv files")
    ap.add_argument("--balance", type=float, default=10.0)
    ap.add_argument("--stake-frac", type=float, default=0.25)
    ap.add_argument("--stake-cap", type=float, default=None, help="e.g. 1.0 to cap stake at $1")
    ap.add_argument("--stake-min", type=float, default=0.0, help="e.g. 0.35 to skip trades below $0.35")
    ap.add_argument("--costs", default="0,0.05,0.1,0.2,0.4", help="round-trip cost %% of notional, comma list")
    a = ap.parse_args()
    rows = []
    for path in a.csv:
        bars = load(path); name = os.path.basename(path).replace("_1h.csv", "")
        print(f"{name}: {len(bars)} bars {fmt(bars[0][0])} -> {fmt(bars[-1][0])}")
        for cpct in [float(x) for x in a.costs.split(",")]:
            res = backtest(bars, a.balance, a.stake_frac, a.stake_cap, a.stake_min, cpct / 100)
            s = summarize(name, bars, res, a.balance, cpct / 100); s["cost_rt_pct"] = cpct
            rows.append(s)
            if cpct == float(a.costs.split(",")[0]):
                reasons = {}
                for t in res["trades"]: reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
                print(f"  exit reasons @cost {cpct}%: {reasons}; period {s['period']}")
    print(); print_table(rows)
