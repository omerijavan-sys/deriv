"""MODEL check, not market data: V4-C on simulated R_75-like paths.

Deriv describes Volatility 75 as a generated series with constant 75% annualised volatility.
Here: zero-drift GBM (price is a martingale => no strategy can have positive expectancy
before costs), 1-minute substeps aggregated into 1h OHLC so intrabar highs/lows are realistic.
Shows the distribution of V4-C outcomes on a market with, by construction, no edge.
"""
import numpy as np, sys
import v4c_backtest as v

def path(rng, hours, sigma=0.75, sub=60, p0=100000.0):
    dt = 1 / (365 * 24 * sub)
    z = rng.standard_normal(hours * sub)
    lr = -0.5 * sigma**2 * dt + sigma * np.sqrt(dt) * z
    px = p0 * np.exp(np.cumsum(lr)).reshape(hours, sub)
    opens = np.concatenate([[p0], px[:-1, -1]])
    highs = np.maximum(px.max(1), opens); lows = np.minimum(px.min(1), opens)
    return [(i * 3600, float(opens[i]), float(highs[i]), float(lows[i]), float(px[i, -1])) for i in range(hours)]

N = int(sys.argv[1]) if len(sys.argv) > 1 else 300
rng = np.random.default_rng(7)
for cost in [0.0, 0.001]:
    rets, ntr, exps, dds, wrs = [], [], [], [], []
    rng = np.random.default_rng(7)
    for _ in range(N):
        bars = path(rng, 8760 + 200)
        res = v.backtest(bars, cost_rt=cost)
        s = v.summarize("sim", bars, res, 10.0, cost)
        rets.append(s["return_pct"]); ntr.append(s["trades"]); exps.append(s["expectancy_pct_per_trade"])
        dds.append(s["max_dd_pct"]); wrs.append(s["win_rate_pct"])
    rets, exps = np.array(rets), np.array(exps)
    tot_trades = sum(ntr)
    print(f"cost_rt={cost*100:.2f}%  paths={N}  trades/yr mean={np.mean(ntr):.1f}  win%={np.mean(wrs):.1f}")
    print(f"  annual return %: mean={rets.mean():.2f}  median={np.median(rets):.2f}  "
          f"p5={np.percentile(rets,5):.2f}  p95={np.percentile(rets,95):.2f}  share>0={np.mean(rets>0)*100:.0f}%")
    print(f"  expectancy per trade % of stake: mean={exps.mean():.3f}  (std err {exps.std()/np.sqrt(N):.3f})")
    print(f"  max DD % mean={np.mean(dds):.2f}  worst={np.max(dds):.2f}")
