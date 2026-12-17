"""Deterministic checks of the V4-C engine on hand-built bars (NOT market data)."""
import v4c_backtest as v

def bar(t, o, h, l, c): return (t * 3600, o, h, l, c)

def series_with_signal():
    # 250 bars rising slowly (keeps close > EMA200), then a dip (RSI<35), then recovery (RSI cross 40)
    bars, px, t = [], 100.0, 0
    for _ in range(250):
        nx = px * 1.002; bars.append(bar(t, px, nx, px, nx)); px = nx; t += 1
    for _ in range(12):
        nx = px * 0.995; bars.append(bar(t, px, px, nx, nx)); px = nx; t += 1
    for _ in range(4):
        nx = px * 1.004; bars.append(bar(t, px, nx, px, nx)); px = nx; t += 1
    return bars, px, t

def test_stop_loss():
    bars, px, t = series_with_signal()
    res0 = v.backtest(bars + [bar(t, px, px, px, px)])
    assert len(res0["trades"]) == 1 and res0["trades"][0]["reason"] == "end", res0["trades"]
    entry = res0["trades"][0]["entry"]
    # next bar dumps 5%: must exit at exactly -2% (stop), not -5%
    bars2 = bars + [bar(t, px, px, px * 0.95, px * 0.95)]
    tr = v.backtest(bars2)["trades"]
    assert tr[0]["reason"] == "stop" and abs(tr[0]["exit"] / tr[0]["entry"] - 0.98) < 1e-9, tr

def test_trailing():
    bars, px, t = series_with_signal()
    b = list(bars)
    b.append(bar(t, px, px * 1.05, px, px * 1.05)); t += 1           # +5% -> trailing on, peak=1.05
    hi = px * 1.05
    b.append(bar(t, hi, hi, hi * 0.97, hi * 0.97)); t += 1          # falls 3% -> exit at peak*0.99
    tr = v.backtest(b)["trades"]
    assert tr[0]["reason"] == "trail" and abs(tr[0]["exit"] - hi * 0.99) < 1e-9, tr
    assert tr[0]["pnl"] > 0

def test_cooldown_and_costs():
    bars, px, t = series_with_signal()
    b = bars + [bar(t, px, px, px * 0.95, px * 0.95)]
    r0 = v.backtest(b, cost_rt=0.0); r1 = v.backtest(b, cost_rt=0.002)
    d = r0["balance"] - r1["balance"]; stake = r0["trades"][0]["stake"]
    assert abs(d - stake * 0.002) < 1e-12, d
    assert abs(stake - 2.5) < 1e-12  # 25% of $10

def test_stake_cap():
    bars, px, t = series_with_signal()
    r = v.backtest(bars + [bar(t, px, px, px, px)], stake_cap=1.0, stake_min=0.35)
    assert r["trades"][0]["stake"] == 1.0

for f in [test_stop_loss, test_trailing, test_cooldown_and_costs, test_stake_cap]:
    f(); print("PASS", f.__name__)
