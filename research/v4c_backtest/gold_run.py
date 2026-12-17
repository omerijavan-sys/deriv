"""V4-C on gold (Yahoo GC=F futures). Windows + costs + Deriv-multiplier tiny-account check."""
import calendar, v4c_backtest as v
D = lambda s: calendar.timegm(__import__("time").strptime(s, "%Y-%m-%d"))
h1 = v.load("data/GC_1h_730d.csv"); d1 = v.load("data/GC_1d_2022_2024.csv")
windows = [
  ("1h last 365d (2025-12-17..2026-12-17)", h1, D("2025-12-17"), None),
  ("1h 2024-12-17..2025-12-17", h1, D("2024-12-17"), D("2025-12-17")),
  ("1h earliest avail (2024-08..2024-12, bull tail)", h1, 0, D("2024-12-31")),
  ("1d 2023-2024 bull (daily approx)", d1, D("2023-01-01"), None),
]
def cut(bars, end): return [b for b in bars if end is None or b[0] < end]
print("| window | trades | win % | ret 0% | ret 0.05% | ret 0.10% | max DD % | worst loss (% stake) | avg win / avg loss (% stake) | buy&hold % |")
print("|---|---|---|---|---|---|---|---|---|---|")
for name, bars, frm, end in windows:
    b = cut(bars, end)
    if frm == 0: frm = b[200][0]
    r = {c: v.summarize(name, b, v.backtest(b, cost_rt=c/100, trade_from=frm), 10.0, c/100, frm) for c in (0, 0.05, 0.1)}
    s = r[0]
    print(f"| {name} | {s['trades']} | {s['win_rate_pct']:.0f} | {r[0]['return_pct']:+.2f} | {r[0.05]['return_pct']:+.2f} | "
          f"{r[0.1]['return_pct']:+.2f} | {s['max_dd_pct']:.2f} | {s['worst_loss_pct_of_stake']:.2f} | "
          f"{s['avg_win_pct_of_stake']:+.2f} / {s['avg_loss_pct_of_stake']:+.2f} | {s['bh_return_pct']:+.1f} |")

print("\nDeriv Multiplier check: $3.80 balance, stake=min(25%,$1), skip <$0.35, 1h last 365d")
print("| multiplier | cost on notional | trades | final $ | return % | max DD % | worst trade (% stake) |")
print("|---|---|---|---|---|---|---|")
b = h1; frm = D("2025-12-17")
for lev in (1, 10, 50, 100, 200):
    for c in (0.05, 0.1):
        res = v.backtest(b, start_balance=3.80, stake_cap=1.0, stake_min=0.35, cost_rt=c/100, trade_from=frm, lev=lev)
        s = v.summarize("m", b, res, 3.80, c/100, frm)
        print(f"| x{lev} | {c}% | {s['trades']} | {s['final_balance']:.2f} | {s['return_pct']:+.1f} | {s['max_dd_pct']:.1f} | {s['worst_loss_pct_of_stake']:.0f} |")
